import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

from .common import git_revision, machine_info, run
from .git_churn import check_repo
from .ninja_parser import compile_commands, parse_deps, parse_log, summarize
from .trace_parser import collect_traces


def inspect_build(repo, build_dir, single_build=False, timeout=600):
    repo = check_repo(repo)
    build_dir = Path(build_dir).resolve()
    commands = compile_commands(build_dir / "compile_commands.json", repo)
    records = parse_log((build_dir / ".ninja_log").read_text(encoding="utf-8"))
    deps = parse_deps(run(["ninja", "-C", build_dir, "-t", "deps"], repo, timeout))
    ninja = summarize(records, deps, commands, build_dir, repo, single_build)
    traces = collect_traces(ninja["objects"], commands, build_dir, repo)
    warnings = []
    if not single_build:
        warnings.append("Existing Ninja logs can mix builds. Timings are the latest per output; no build wall time is inferred.")
    if ninja["stale_outputs"]:
        warnings.append(f"Excluded {len(ninja['stale_outputs'])} stale dependency records from fanout.")
    if traces["missing_objects"]:
        warnings.append(f"Missing traces for {len(traces['missing_objects'])} objects; unobserved header costs are unknown.")
    if traces["trace_count"] and not traces["headers"]:
        warnings.append("No header Source spans were observed. Trace granularity may hide short includes.")
    dirty = bool(run(["git", "status", "--porcelain", "--untracked-files=no"], repo).strip())
    if dirty:
        warnings.append("Tracked working-tree changes exist. Build contents may differ from the recorded Git commit.")
    return {
        "schema_version": 1, "kind": "profile", "repo": str(repo),
        "revision": git_revision(repo), "tracked_changes": dirty,
        "captured_at": datetime.now(timezone.utc).isoformat(), "build_dir": str(build_dir),
        "machine": machine_info(), "build_wall_seconds": None,
        "ninja": ninja, "traces": traces, "warnings": warnings,
    }


def tool_versions(compiler, cwd):
    return {name: run([command, "--version"], cwd).strip()
            for name, command in [("compiler", compiler), ("cmake", "cmake"), ("ninja", "ninja"), ("git", "git")]}


def profile_build(repo, build_dir, compiler="clang++", jobs=2, cmake_args=(), timeout=600):
    repo = check_repo(repo)
    build_dir = Path(build_dir).resolve()
    if jobs < 1:
        raise ValueError("jobs must be positive")
    if not (repo / "CMakeLists.txt").is_file():
        raise ValueError("Repository has no top-level CMakeLists.txt")
    if build_dir.exists() and any(build_dir.iterdir()):
        raise ValueError("Profiling requires a new or empty build directory; existing files are never removed")
    compiler = shutil.which(compiler)
    if compiler is None:
        raise ValueError("Clang C++ compiler not found; pass --compiler /path/to/clang++")
    # Keep the executable name: resolving clang++'s symlink changes it into the C driver.
    compiler = os.path.abspath(compiler)
    versions = tool_versions(compiler, repo)
    if "clang" not in versions["compiler"].lower():
        raise ValueError("profile requires Clang for -ftime-trace; inspect supports builds without traces")
    reserved = {
        "CMAKE_CXX_COMPILER", "CMAKE_CXX_FLAGS", "CMAKE_EXPORT_COMPILE_COMMANDS",
        "CMAKE_CXX_COMPILER_LAUNCHER", "CMAKE_C_COMPILER_LAUNCHER", "CMAKE_UNITY_BUILD",
    }
    for arg in cmake_args:
        if not arg.startswith("-D") or "=" not in arg:
            raise ValueError("Extra CMake arguments must use -DNAME=VALUE")
        key = arg[2:].split("=", 1)[0].split(":", 1)[0]
        if key in reserved:
            raise ValueError(f"BuildScope controls {key}; it cannot be overridden")
    build_dir.mkdir(parents=True, exist_ok=True)
    configure = [
        "cmake", "-S", repo, "-B", build_dir, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
        f"-DCMAKE_CXX_COMPILER={compiler}",
        "-DCMAKE_CXX_FLAGS=-ftime-trace -ftime-trace-granularity=500",
        "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON", "-DCMAKE_CXX_COMPILER_LAUNCHER=",
        "-DCMAKE_C_COMPILER_LAUNCHER=", "-DCMAKE_UNITY_BUILD=OFF", *cmake_args,
    ]
    run(configure, repo, timeout, log=build_dir / "configure.log")
    build = ["ninja", "-C", build_dir, "-j", str(jobs)]
    started = time.perf_counter()
    run(build, repo, timeout, log=build_dir / "build.log")
    elapsed = time.perf_counter() - started
    result = inspect_build(repo, build_dir, single_build=True, timeout=timeout)
    result.update({
        "build_wall_seconds": elapsed, "tools": versions, "jobs": jobs,
        "configure_command": [str(arg) for arg in configure],
        "build_command": [str(arg) for arg in build],
        "cache_state": "New build tree; compiler launchers disabled; filesystem cache uncontrolled.",
    })
    if not result["traces"]["trace_count"]:
        raise ValueError(f"Build finished but no Clang traces were found. Check {build_dir / 'build.log'}")
    return result
