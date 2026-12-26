import argparse
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path


REVISION = "2b60af89e23d28eefc081bc930831ee9d45ea58b"


def run(command, check=True):
    return subprocess.run([str(part) for part in command], check=check)


def measure(command, output):
    completed = run(command, check=False)
    if not output.is_file() or not json.loads(output.read_text()).get("complete"):
        raise RuntimeError(f"Measurement stopped before completion; inspect {output}")
    return completed.returncode


def main():
    parser = argparse.ArgumentParser(description="Repeat the Catch2 comparison and 30-commit replay.")
    parser.add_argument("destination", type=Path)
    parser.add_argument("--compiler", default="clang++")
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    root = args.destination.resolve()
    if root.exists() and any(root.iterdir()):
        parser.error("destination must be new or empty")
    if args.jobs < 1:
        parser.error("jobs must be positive")
    compiler = shutil.which(args.compiler)
    if compiler is None:
        parser.error(f"compiler not found: {args.compiler}")
    compiler = str(Path(compiler).absolute())
    root.mkdir(parents=True, exist_ok=True)
    repo = root / "Catch2"
    clone_catch2(repo)
    return collect(root, repo, compiler, args.jobs)


def clone_catch2(repo):
    run(["git", "clone", "--branch", "v3.8.1", "--depth", "750", "https://github.com/catchorg/Catch2.git", repo])
    actual = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    if actual != REVISION:
        raise RuntimeError(f"Catch2 tag moved: expected {REVISION}, found {actual}")


def collect(root, repo, compiler, jobs):
    cli = [sys.executable, "-m", "buildscope"]
    flags = ["--compiler", compiler, "--jobs", jobs, "--cmake-arg=-DCATCH_BUILD_TESTING=OFF"]
    profile, churn, plan = root / "profile.json", root / "churn.json", root / "unity.cmake"
    run([*cli, "profile", "--repo", repo, "--build-dir", root / "profile-build", "--out", profile, *flags])
    run([*cli, "churn", "--repo", repo, "--profile", profile, "--out", churn])
    run([*cli, "unity-plan", "--profile", profile, "--churn", churn, "--batch-size", "8", "--out", plan])
    check = Path(__file__).with_name("check_catch2.py").resolve()
    # Quote argv fields because the CLI splits this string without invoking a shell.
    verification = shlex.join([sys.executable, str(check), "{source}", "{build}", "{compiler}"])
    common = ["--repo", repo, "--target", "Catch2", "--test-command", verification, *flags]
    benchmark, replay = root / "benchmark.json", root / "replay.json"
    pch = [f"--pch-header=<{header}>" for header in ["string", "vector", "sstream", "algorithm", "map"]]
    benchmark_status = measure([*cli, "benchmark", *common, "--work-dir", root / "five-way", "--out", benchmark,
         "--unity-plan", plan, "--cpp", "src/catch2/catch_version.cpp",
         "--header", "src/catch2/internal/catch_stringref.hpp", "--repeats", "3", *pch], benchmark)
    replay_status = measure([*cli, "replay", *common, "--work-dir", root / "replay", "--out", replay,
         "--commits", "30", "--training-commits", "500", "--batch-size", "8"], replay)
    training = root / "training-amplifiers.csv"
    run([*cli, "churn", "--repo", root / "replay/source", "--profile", root / "replay/training-profile.json",
         "--out", training])
    run([*cli, "report", "--input", benchmark, "--replay", replay,
         "--churn", training.with_suffix(".json"), "--out", root / "index.html"])
    return 1 if benchmark_status or replay_status else 0


if __name__ == "__main__":
    sys.exit(main())
