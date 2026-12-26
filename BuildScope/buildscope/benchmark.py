from datetime import datetime, timezone
from pathlib import Path

from .common import read_json, run, save_json
from .measurements import (CACHED, CONFIGURATIONS, cache_environment, configure, environment_record,
                           executable, measured_build, prepare_workspace, summarize_rows, verify)


def probe_file(source, relative):
    path = (source / relative).resolve()
    if not path.is_relative_to(source) or not path.is_file():
        raise ValueError(f"Probe must be a file inside the cloned repository: {relative}")
    return path


def run_probe(path, label, trial, source, build, args, env, ccache):
    original = path.read_bytes()
    try:
        marker = f'\nstatic_assert(sizeof(char) == 1, "BuildScope {label} probe {trial}");\n'
        path.write_bytes(original + marker.encode())
        row = measured_build(source, build, args.target, args.jobs, ccache, env, build / f"{label}.log", args.timeout)
        if row["status"] == "ok" and row["compile_jobs"] == 0:
            row.update(status="failed", error=f"{label} did not rebuild the selected target")
        return row
    finally:
        path.write_bytes(original)
        run(["ninja", "-C", build, "-j", str(args.jobs), args.target], source, args.timeout,
            log=build / f"restore-{label}.log", env=env)


def trial_rows(source, build, mode, trial, args, env, ccache, plan):
    configured = configure(source, build, args.target, mode, args.compiler, args.ccache, plan,
                           args.pch_header, args.cmake_arg, env, args.timeout)
    cold = measured_build(source, build, args.target, args.jobs, ccache, env, build / "cold-clean.log", args.timeout)
    cold.update(scenario="cold-clean", configure_seconds=configured["seconds"], configure_command=configured["command"])
    if cold["status"] == "ok":
        try:
            cold["verified"] = verify(args.test_command, source, build, args.compiler, env, build / "verify.log", args.timeout)
        except RuntimeError as error:
            cold.update(status="failed", verified=False, error=str(error))
    yield cold
    if cold["status"] != "ok":
        return
    yield {**measured_build(source, build, args.target, args.jobs, ccache, env, build / "no-op.log", args.timeout), "scenario": "no-op"}
    for label, relative in [("edit-cpp", args.cpp), ("edit-header", args.header)]:
        row = run_probe(probe_file(source, relative), label, trial, source, build, args, env, ccache)
        row["scenario"] = label
        yield row
    run(["ninja", "-C", build, "-t", "clean"], source, args.timeout, env=env)
    yield {**measured_build(source, build, args.target, args.jobs, ccache, env, build / "warm-clean.log", args.timeout), "scenario": "warm-clean"}


def benchmark(args):
    if args.repeats < 1:
        raise ValueError("repeats must be positive")
    plan = Path(args.unity_plan).resolve()
    metadata = read_json(plan.with_suffix(".json"))
    if not plan.is_file() or metadata.get("kind") != "unity_plan":
        raise ValueError("Supply a generated unity plan with its JSON manifest")
    args.compiler, args.ccache = executable(args.compiler), executable(args.ccache)
    source, revision = prepare_workspace(args.repo, args.work_dir)
    if metadata["revision"] != revision:
        raise ValueError("Unity plan and benchmark repository must refer to the same commit")
    probe_file(source, args.cpp)
    probe_file(source, args.header)
    result = {"schema_version": 1, "kind": "benchmark", "revision": revision, "target": args.target,
              "captured_at": datetime.now(timezone.utc).isoformat(), "jobs": args.jobs,
              "repeats": args.repeats, "cpp_probe": args.cpp, "header_probe": args.header,
              "pch_headers": args.pch_header, "test_command": args.test_command,
              "environment": environment_record(args.compiler, args.ccache, source), "rows": [], "complete": False,
              "warnings": ["Token-changing static_assert probes are synthetic edits, not historical developer changes.",
                           "P95 over three repeats is the maximum sample, not a stable tail-latency estimate."]}
    save_json(args.out, result)
    # Rotate the configuration order between trials to reduce a fixed-order warm-up bias.
    for trial in range(args.repeats):
        order = list(CONFIGURATIONS[trial % 5:] + CONFIGURATIONS[:trial % 5])
        for mode in order:
            build = Path(args.work_dir).resolve() / f"{mode}-{trial + 1}"
            env = cache_environment(build.parent / "caches" / f"{mode}-{trial + 1}")
            cache = args.ccache if mode in CACHED else None
            for row in trial_rows(source, build, mode, trial, args, env, cache, plan):
                commands = row.pop("commands")
                if "timeline" not in result and row["scenario"] == "cold-clean":
                    result["timeline"] = commands
                row.update(configuration=mode, trial=trial + 1)
                result["rows"].append(row)
                result["summary"] = summarize_rows(result["rows"])
                save_json(args.out, result)
                print(f"{mode} trial {trial + 1}: {row['scenario']} {row['status']} {row['seconds']:.3f}s", flush=True)
    result["complete"] = True
    save_json(args.out, result)
    return result
