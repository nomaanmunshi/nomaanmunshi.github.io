import math
import os
import shlex
import shutil
import statistics
import time
from collections import defaultdict
from pathlib import Path

from .common import git_revision, machine_info, run, save_json
from .git_churn import check_repo
from .ninja_parser import parse_log
from .unity_planner import cmake_literal


CONFIGURATIONS = ("baseline", "pch", "ccache", "naive-unity", "churn-unity")
CACHED = {"ccache", "naive-unity", "churn-unity"}


def executable(name):
    path = shutil.which(name)
    if path is None:
        raise ValueError(f"Executable not found: {name}")
    return os.path.abspath(path)


def prepare_workspace(repo, work_dir):
    repo = check_repo(repo)
    if run(["git", "status", "--porcelain", "--untracked-files=no"], repo).strip():
        raise ValueError("Benchmark input has tracked changes; commit or stash them first")
    work_dir = Path(work_dir).resolve()
    if work_dir.exists() and any(work_dir.iterdir()):
        raise ValueError("Use a new or empty work directory; existing files are never deleted")
    if repo == work_dir or repo.is_relative_to(work_dir):
        raise ValueError("Work directory must not contain the input repository")
    work_dir.mkdir(parents=True, exist_ok=True)
    source = work_dir / "source"
    run(["git", "clone", "--no-hardlinks", "--no-checkout", repo, source], work_dir)
    revision = git_revision(repo)
    run(["git", "checkout", "--detach", revision], source)
    return source, revision


def cache_environment(cache_dir):
    cache_dir = Path(cache_dir).resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)
    config = cache_dir / "ccache.conf"
    config.write_text("max_size = 2G\nremote_storage =\nsloppiness =\n", encoding="utf-8")
    env = {key: value for key, value in os.environ.items() if not key.startswith("CCACHE_")}
    env.update(CCACHE_DIR=str(cache_dir), CCACHE_CONFIGPATH=str(config))
    return env


def cache_stats(ccache, cwd, env):
    if ccache is None:
        return {}
    text = run([ccache, "--print-stats"], cwd, env=env)
    return {key: int(value) for key, value in (line.split() for line in text.splitlines() if line.strip())}


def cache_delta(before, after):
    delta = {key: after.get(key, 0) - before.get(key, 0) for key in after}
    hits = delta.get("direct_cache_hit", 0) + delta.get("preprocessed_cache_hit", 0)
    misses = delta.get("cache_miss", 0)
    if hits < 0 or misses < 0:
        raise ValueError("ccache counters decreased during a measured build")
    return {"hits": hits, "misses": misses,
            "hit_percent": 100 * hits / (hits + misses) if hits + misses else None,
            "counters": delta}


def hook_text(target, mode, unity_plan=None, pch_headers=(), batch_size=8):
    lines = ["function(_buildscope_settings)", f"  set(_target {cmake_literal(target)})",
             '  if(NOT TARGET "${_target}")', '    message(FATAL_ERROR "BuildScope target is missing: ${_target}")',
             "  endif()", '  set_target_properties("${_target}" PROPERTIES UNITY_BUILD OFF DISABLE_PRECOMPILE_HEADERS ON)']
    if mode == "pch":
        if not pch_headers:
            raise ValueError("PCH comparison requires at least one --pch-header")
        lines += ['  set_property(TARGET "${_target}" PROPERTY DISABLE_PRECOMPILE_HEADERS OFF)',
                  '  target_precompile_headers("${_target}" PRIVATE ' + " ".join(cmake_literal(h) for h in pch_headers) + ")"]
    elif mode == "naive-unity":
        lines.append('  set_target_properties("${_target}" PROPERTIES UNITY_BUILD ON UNITY_BUILD_MODE BATCH UNITY_BUILD_BATCH_SIZE ' + str(batch_size) + ")")
    elif mode == "churn-unity":
        if unity_plan is None:
            raise ValueError("Churn-aware comparison requires a unity plan")
        lines += [f"  include({cmake_literal(str(Path(unity_plan).resolve()))})",
                  '  buildscope_apply_unity("${_target}" "${CMAKE_SOURCE_DIR}")']
    lines += ["endfunction()", "cmake_language(DEFER CALL _buildscope_settings)", ""]
    return "\n".join(lines)


def configure(source, build, target, mode, compiler, ccache, plan, pch, args, env, timeout):
    build = Path(build)
    build.mkdir(parents=True, exist_ok=True)
    hook = build / "buildscope-settings.cmake"
    hook.write_text(hook_text(target, mode, plan, pch), encoding="utf-8")
    for arg in args:
        key = arg[2:].split("=", 1)[0].split(":", 1)[0] if arg.startswith("-D") else ""
        if not key or "=" not in arg or key.startswith(("CMAKE_", "BUILDSCOPE_")):
            raise ValueError("Extra benchmark settings must be project-specific -DNAME=VALUE arguments")
    launcher = ccache if mode in CACHED else ""
    command = ["cmake", "-S", source, "-B", build, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
               f"-DCMAKE_CXX_COMPILER={compiler}", "-DCMAKE_CXX_FLAGS=", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
               f"-DCMAKE_CXX_COMPILER_LAUNCHER={launcher}", f"-DCMAKE_C_COMPILER_LAUNCHER={launcher}",
               "-DCMAKE_UNITY_BUILD=OFF", "-DCMAKE_DISABLE_PRECOMPILE_HEADERS=ON",
               f"-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES={hook}", *args]
    started = time.perf_counter()
    run(command, source, timeout, log=build / "configure.log", env=env)
    return {"seconds": time.perf_counter() - started, "command": [str(part) for part in command]}


def measured_build(source, build, target, jobs, ccache, env, log, timeout=600):
    build = Path(build)
    # Keep one record per old output so Ninja will append without compacting during this run.
    run(["ninja", "-C", build, "-t", "recompact"], source, timeout, env=env)
    path = build / ".ninja_log"
    before_log = path.read_bytes() if path.exists() else b""
    before_cache = cache_stats(ccache, source, env)
    command = ["ninja", "-C", build, "-j", str(jobs), target]
    started = time.perf_counter()
    error = None
    try:
        run(command, source, timeout, log=log, env=env)
    except RuntimeError as caught:
        error = str(caught)
    elapsed = time.perf_counter() - started
    after_log = path.read_bytes() if path.exists() else b""
    if before_log and not after_log.startswith(before_log):
        raise ValueError("Ninja log changed unexpectedly; cannot count executed commands safely")
    header = after_log.split(b"\n", 1)[0].decode() if after_log else "# ninja log v5"
    tail = after_log[len(before_log):].decode() if before_log else after_log.partition(b"\n")[2].decode()
    records = parse_log(header + "\n" + tail)
    commands_log = Path(log).with_suffix(".commands.json")
    save_json(commands_log, records)
    cache = cache_delta(before_cache, cache_stats(ccache, source, env)) if ccache else None
    if cache:
        save_json(Path(log).with_suffix(".cache.json"), cache)
        cache["counters"] = {key: value for key, value in cache["counters"].items() if value}
    return {
        "status": "failed" if error else "ok", "error": error, "seconds": elapsed,
        "compile_jobs": sum(Path(row["output"]).suffix in {".o", ".obj"} for row in records),
        "pch_jobs": sum(Path(row["output"]).suffix in {".pch", ".gch"} for row in records),
        "commands": records, "command": [str(part) for part in command],
        "cache": cache, "log": str(log), "commands_log": str(commands_log),
    }


def verify(command, source, build, compiler, env, log, timeout):
    if not command:
        return None
    args = [part.format(source=source, build=build, compiler=compiler) for part in shlex.split(command)]
    run(args, source, timeout, log=log, env=env)
    return True


def environment_record(compiler, ccache, source):
    versions = {name: run([path, "--version"], source).strip() for name, path in
                [("compiler", compiler), ("cmake", "cmake"), ("ninja", "ninja"), ("ccache", ccache), ("git", "git")]}
    return {"machine": machine_info(), "tools": versions,
            "cache_conditions": "Dedicated cache per configuration/trial; filesystem caches uncontrolled; no trace instrumentation."}


def summarize_rows(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["configuration"], row.get("scenario", "commit"))].append(row)
    summaries = []
    for (configuration, scenario), samples in sorted(grouped.items()):
        good = [row for row in samples if row["status"] == "ok"]
        times = sorted(row["seconds"] for row in good)
        hits = sum((row.get("cache") or {}).get("hits", 0) for row in good)
        misses = sum((row.get("cache") or {}).get("misses", 0) for row in good)
        summaries.append({"configuration": configuration, "scenario": scenario, "samples": len(good),
                          "failures": len(samples) - len(good), "median_seconds": statistics.median(times) if times else None,
                          "min_seconds": min(times) if times else None, "max_seconds": max(times) if times else None,
                          "p95_seconds": times[math.ceil(0.95 * len(times)) - 1] if times else None,
                          "cache_hit_percent": 100 * hits / (hits + misses) if hits + misses else None,
                          "compile_jobs": sum(row.get("compile_jobs", 0) for row in good)})
    return summaries
