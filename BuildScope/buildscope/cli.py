import argparse
import sys
from pathlib import Path

from . import __version__
from .common import read_json, save_json
from .git_churn import analyze_history, rank_headers, write_csv
from .runner import inspect_build, profile_build
from .unity_planner import load_inputs, make_plan, write_plan


def positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return number


def add_profile_commands(commands):
    for name in ["profile", "inspect"]:
        command = commands.add_parser(name, help="Build with Clang traces" if name == "profile" else "Read an existing Ninja build")
        command.add_argument("--repo", required=True, type=Path)
        command.add_argument("--build-dir", required=True, type=Path)
        command.add_argument("--out", required=True, type=Path)
        command.add_argument("--timeout", type=positive_int, default=600)
        if name == "profile":
            command.add_argument("--compiler", default="clang++")
            command.add_argument("--jobs", type=positive_int, default=2)
            command.add_argument("--cmake-arg", action="append", default=[], help="Use --cmake-arg=-DNAME=VALUE")


def add_measurement_commands(commands):
    for name in ["benchmark", "replay"]:
        command = commands.add_parser(name, help="Compare five build configurations" if name == "benchmark" else "Replay actual historical Git checkouts")
        command.add_argument("--repo", required=True, type=Path)
        command.add_argument("--work-dir", required=True, type=Path)
        command.add_argument("--target", required=True)
        command.add_argument("--out", required=True, type=Path)
        command.add_argument("--compiler", default="clang++")
        command.add_argument("--ccache", default="ccache")
        command.add_argument("--jobs", type=positive_int, default=2)
        command.add_argument("--timeout", type=positive_int, default=600)
        command.add_argument("--cmake-arg", action="append", default=[])
        command.add_argument("--test-command", help="Optional argv string; supports {source}, {build}, {compiler}. No shell is used.")
        if name == "benchmark":
            command.add_argument("--unity-plan", required=True, type=Path)
            command.add_argument("--cpp", required=True)
            command.add_argument("--header", required=True)
            command.add_argument("--pch-header", action="append", default=[])
            command.add_argument("--repeats", type=positive_int, default=3)
        else:
            command.add_argument("--commits", type=positive_int, default=30)
            command.add_argument("--training-commits", type=positive_int, default=500)
            command.add_argument("--batch-size", type=positive_int, default=8)


def parser():
    root = argparse.ArgumentParser(description="Inspect C++ build costs and rank frequently edited headers.")
    root.add_argument("--version", action="version", version=__version__)
    commands = root.add_subparsers(dest="command", required=True)
    add_profile_commands(commands)
    churn = commands.add_parser("churn", help="Rank header fanout, Git edit frequency, and observed parse cost")
    churn.add_argument("--repo", required=True, type=Path)
    churn.add_argument("--profile", required=True, type=Path)
    churn.add_argument("--commits", type=positive_int, default=500)
    churn.add_argument("--out", required=True, type=Path, help="JSON output; a .csv selects CSV plus a JSON sidecar")
    unity = commands.add_parser("unity-plan", help="Generate opt-in, churn-aware CMake unity groups")
    unity.add_argument("--profile", required=True, type=Path)
    unity.add_argument("--churn", required=True, type=Path, help="Churn JSON, or CSV with its JSON sidecar")
    unity.add_argument("--batch-size", type=positive_int, default=8)
    unity.add_argument("--hot-fraction", type=float, default=0.2)
    unity.add_argument("--out", required=True, type=Path)
    report = commands.add_parser("report", help="Write a standalone interactive HTML report")
    report.add_argument("--input", required=True, type=Path)
    report.add_argument("--replay", type=Path)
    report.add_argument("--churn", type=Path)
    report.add_argument("--out", required=True, type=Path)
    add_measurement_commands(commands)
    return root


def print_profile(result, output):
    print(f"Objects: {result['ninja']['object_count']}; Clang traces: {result['traces']['trace_count']}")
    elapsed = result["build_wall_seconds"]
    if elapsed is not None:
        print(f"Build wall time: {elapsed:.3f}s")
    for row in result["ninja"]["slowest_objects"][:5]:
        print(f"  {row['duration_ms']:>7} ms  {row['source'] or row['output']}")
    for warning in result["warnings"]:
        print(f"Warning: {warning}", file=sys.stderr)
    print(f"Saved {output}")


def churn_command(args):
    profile = read_json(args.profile)
    if profile.get("kind") != "profile" or profile.get("schema_version") != 1:
        raise ValueError("Expected a BuildScope v1 profile")
    if Path(profile["repo"]).resolve() != args.repo.resolve():
        raise ValueError("Profile belongs to a different repository path")
    history = analyze_history(args.repo, args.commits, profile["revision"])
    rows = rank_headers(profile, history)
    result = {
        "schema_version": 1, "kind": "churn", "repo": str(args.repo.resolve()),
        "history": history, "headers": rows,
        "warnings": [*profile.get("warnings", []),
                     "Score is a ranking heuristic. Inclusive header times overlap and are not additive rebuild savings."],
    }
    if history["shallow_repository"]:
        result["warnings"].append("Repository is shallow; edit counts cover only available commits.")
    if args.out.suffix.lower() == ".csv":
        write_csv(args.out, rows)
        save_json(args.out.with_suffix(".json"), result)
    else:
        save_json(args.out, result)
    print(f"Analyzed {history['analyzed_commits']} non-merge commits; ranked {len(rows)} headers")
    for row in rows[:10]:
        score = f"{row['score_ms']:.1f}" if row["score_ms"] is not None else "unknown"
        print(f"  score={score:>10}  fanout={row['fanout']:>4}  edits={row['edit_frequency']:>3}  {row['header']}")
    for warning in result["warnings"]:
        print(f"Warning: {warning}", file=sys.stderr)
    print(f"Saved {args.out}")


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "report":
            from .report import write_report
            path = write_report(args.input, args.out, args.replay, args.churn)
            print(f"Saved {path}")
            return 0
        if args.command in {"benchmark", "replay"}:
            if args.command == "benchmark":
                from .benchmark import benchmark
                result = benchmark(args)
            else:
                from .commit_replay import replay
                result = replay(args)
            return 1 if any(row["status"] != "ok" for row in result["rows"]) else 0
        if args.command == "unity-plan":
            profile, history = load_inputs(args.profile, args.churn)
            plan = make_plan(profile, history, args.batch_size, args.hot_fraction)
            write_plan(args.out, plan)
            print(f"Sources: {plan['source_count']}; groups: {len(plan['groups'])}; standalone: {len(plan['standalone'])}")
            print(f"Saved {args.out} and {args.out.with_suffix('.json')}")
            print("Compile and test this plan before use. Grouping alone does not demonstrate a speedup.")
            return 0
        if args.command == "churn":
            churn_command(args)
            return 0
        if args.command == "profile":
            result = profile_build(args.repo, args.build_dir, args.compiler, args.jobs, args.cmake_arg, args.timeout)
        else:
            result = inspect_build(args.repo, args.build_dir, timeout=args.timeout)
        save_json(args.out, result)
        print_profile(result, args.out)
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        print(f"buildscope: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("buildscope: interrupted", file=sys.stderr)
        return 130
