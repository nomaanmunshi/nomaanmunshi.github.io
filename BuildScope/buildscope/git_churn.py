import csv
from collections import Counter
from pathlib import Path

from .common import CPP_SUFFIXES, HEADER_SUFFIXES, run


def check_repo(repo):
    repo = Path(repo).resolve()
    root = Path(run(["git", "rev-parse", "--show-toplevel"], repo).strip()).resolve()
    if root != repo:
        raise ValueError(f"Use the Git repository root: {root}")
    return repo


def analyze_history(repo, commits=500, revision="HEAD"):
    if commits < 1:
        raise ValueError("commits must be positive")
    repo = check_repo(repo)
    revision = run(["git", "rev-parse", "--verify", f"{revision}^{{commit}}"], repo).strip()
    revisions = run([
        "git", "rev-list", "--no-merges", f"--max-count={commits}", revision,
    ], repo).splitlines()
    shallow_path = Path(run(["git", "rev-parse", "--git-path", "shallow"], repo).strip())
    if not shallow_path.is_absolute():
        shallow_path = repo / shallow_path
    boundaries = set(shallow_path.read_text().splitlines()) if shallow_path.is_file() else set()
    skipped = sum(commit in boundaries for commit in revisions)
    # A shallow boundary is not a real root commit. Treating it as one inflates every file's churn.
    revisions = [commit for commit in revisions if commit not in boundaries]
    frequency = Counter()
    for commit in revisions:
        # Per-commit NUL lists preserve spaces, tabs, and newlines in filenames.
        names = run([
            "git", "diff-tree", "--root", "--no-commit-id", "--name-only", "--no-renames",
            "-r", "-z", commit,
        ], repo).split("\0")
        frequency.update(set(name for name in names if name))
    tracked = run(["git", "ls-tree", "-r", "--name-only", "-z", revision], repo).split("\0")
    files = {
        name: frequency[name] for name in sorted(tracked)
        if name and Path(name).suffix in CPP_SUFFIXES | HEADER_SUFFIXES
    }
    return {
        "revision": revision, "requested_commits": commits, "analyzed_commits": len(revisions),
        "skipped_shallow_boundaries": skipped,
        "merge_commits_excluded": True,
        "shallow_repository": run(["git", "rev-parse", "--is-shallow-repository"], repo).strip() == "true",
        "edit_frequency": files,
    }


def rank_headers(profile, history):
    if profile["revision"] != history["revision"]:
        raise ValueError("Profile and Git history refer to different commits")
    fanout = profile["ninja"]["fanout"]
    traces = profile["traces"]["headers"]
    rows = []
    for path, edits in history["edit_frequency"].items():
        if Path(path).suffix not in HEADER_SUFFIXES or path not in fanout:
            continue
        trace = traces.get(path)
        average = trace["average_inclusive_ms"] if trace else None
        rows.append({
            "header": path, "fanout": fanout[path], "edit_frequency": edits,
            "average_parse_ms": average,
            "observed_objects": trace["observed_objects"] if trace else 0,
            "score_ms": fanout[path] * edits * average if average is not None else None,
        })
    return sorted(rows, key=lambda row: (
        row["score_ms"] is None, -(row["score_ms"] or 0), -row["fanout"], row["header"],
    ))


def write_csv(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = ["header", "fanout", "edit_frequency", "average_parse_ms", "observed_objects", "score_ms"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
