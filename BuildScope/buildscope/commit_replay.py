from datetime import datetime, timezone
from pathlib import Path

from .common import run, save_json
from .git_churn import analyze_history
from .measurements import (cache_environment, configure, environment_record, executable, measured_build,
                           prepare_workspace, summarize_rows, verify)
from .runner import profile_build
from .unity_planner import make_plan, write_plan


def split_history(repo, count):
    revisions = run(["git", "rev-list", "--first-parent", f"--max-count={count + 1}", "HEAD"], repo).splitlines()
    if len(revisions) != count + 1:
        raise ValueError(f"Replay needs {count + 1} available first-parent commits")
    chronological = list(reversed(revisions))
    return chronological[0], chronological[1:]


def training_plan(source, root, base, args):
    run(["git", "checkout", "--detach", base], source)
    profile = profile_build(source, root / "training-build", args.compiler, args.jobs, args.cmake_arg, args.timeout)
    history = analyze_history(source, args.training_commits, base)
    plan = make_plan(profile, history, args.batch_size)
    path = root / "training-unity.cmake"
    write_plan(path, plan)
    save_json(root / "training-history.json", history)
    save_json(root / "training-profile.json", profile)
    return path, history


def replay_build(source, root, mode, plan, args, label):
    build = root / mode
    env = cache_environment(root / "caches" / mode)
    configured = configure(source, build, args.target, mode, args.compiler, args.ccache, plan,
                           (), args.cmake_arg, env, args.timeout)
    row = measured_build(source, build, args.target, args.jobs, args.ccache, env, build / f"{label}.log", args.timeout)
    row.pop("commands")
    row["configure_seconds"] = configured["seconds"]
    row["configure_command"] = configured["command"]
    if row["status"] == "ok":
        try:
            row["verified"] = verify(args.test_command, source, build, args.compiler, env, build / f"verify-{label}.log", args.timeout)
        except RuntimeError as error:
            row.update(status="failed", verified=False, error=str(error))
    return row


def replay(args):
    args.compiler, args.ccache = executable(args.compiler), executable(args.ccache)
    source, head = prepare_workspace(args.repo, args.work_dir)
    root = Path(args.work_dir).resolve()
    base, revisions = split_history(source, args.commits)
    plan, history = training_plan(source, root, base, args)
    result = {
        "schema_version": 1, "kind": "replay", "revision": head, "training_revision": base,
        "training_commits": history["analyzed_commits"], "evaluation_revisions": revisions,
        "target": args.target, "jobs": args.jobs, "test_command": args.test_command,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "environment": environment_record(args.compiler, args.ccache, source),
        "rows": [], "priming": [], "complete": False,
        "warnings": ["Plan is frozen at the commit before the evaluation window; newly added sources remain ungrouped.",
                     "P95 uses nearest rank over successful samples only; failures are reported separately.",
                     "CMake configuration and optional verification time are recorded separately or excluded from build time."]}
    save_json(args.out, result)
    modes = ["ccache", "naive-unity", "churn-unity"]
    for mode in modes:
        row = replay_build(source, root, mode, plan, args, "prime")
        row.update(configuration=mode, revision=base)
        result["priming"].append(row)
        save_json(args.out, result)
        if row["status"] != "ok":
            raise RuntimeError(f"Could not prime {mode}; see {row['log']}")
    for index, revision in enumerate(revisions):
        run(["git", "checkout", "--detach", revision], source)
        order = modes[index % 3:] + modes[:index % 3]
        for mode in order:
            try:
                row = replay_build(source, root, mode, plan, args, f"commit-{index + 1:03}")
            except RuntimeError as error:
                row = {"status": "failed", "seconds": None, "error": str(error), "compile_jobs": 0}
            row.update(configuration=mode, revision=revision, commit_index=index + 1)
            result["rows"].append(row)
            result["summary"] = summarize_rows(result["rows"])
            save_json(args.out, result)
            elapsed = f"{row['seconds']:.3f}s" if row["seconds"] is not None else "unmeasured"
            print(f"commit {index + 1}/{len(revisions)} {mode}: {row['status']} {elapsed}", flush=True)
    result["complete"] = True
    save_json(args.out, result)
    return result
