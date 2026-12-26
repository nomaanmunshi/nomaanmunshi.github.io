import json
import re
import shlex
from pathlib import Path

from .common import file_key


DEPS_HEADER = re.compile(r"^(.*): #deps (\d+), deps mtime \d+ \((VALID|STALE)\)$")


def parse_log(text):
    lines = text.splitlines()
    if not lines or lines[0] not in {"# ninja log v5", "# ninja log v6", "# ninja log v7"}:
        raise ValueError("Expected a Ninja log with version 5, 6, or 7")
    latest = {}
    for number, line in enumerate(lines[1:], 2):
        if not line.strip():
            continue
        fields = line.split("\t")
        if len(fields) != 5:
            raise ValueError(f"Malformed Ninja log line {number}")
        try:
            start, end = int(fields[0]), int(fields[1])
            int(fields[2])
        except ValueError as error:
            raise ValueError(f"Invalid Ninja timestamp at line {number}") from error
        if start < 0 or end < start or not fields[3] or not fields[4]:
            raise ValueError(f"Invalid Ninja record at line {number}")
        latest[fields[3]] = {
            "output": fields[3], "start_ms": start, "end_ms": end,
            "duration_ms": end - start, "command_hash": fields[4],
        }
    return sorted(latest.values(), key=lambda row: (row["start_ms"], row["output"]))


def parse_deps(text):
    records = {}
    current = None
    expected = 0
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        match = DEPS_HEADER.match(line)
        if match:
            if current is not None and len(current["dependencies"]) != expected:
                raise ValueError(f"Dependency count mismatch before line {number}")
            output, count, state = match.groups()
            current = {"dependencies": [], "valid": state == "VALID"}
            records[output] = current
            expected = int(count)
        elif line.startswith("    ") and current is not None:
            current["dependencies"].append(line[4:])
        else:
            raise ValueError(f"Malformed Ninja dependency line {number}: {line!r}")
    if current is not None and len(current["dependencies"]) != expected:
        raise ValueError("Dependency count mismatch at end of Ninja output")
    return records


def compile_commands(path, repo):
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError("compile_commands.json must contain a list")
    result = {}
    for row in rows:
        directory = Path(row["directory"])
        output = row.get("output")
        if not output:
            args = row.get("arguments")
            if args is None:
                args = shlex.split(row["command"])
            for index, arg in enumerate(args):
                if arg in {"-o", "/Fo"} and index + 1 < len(args):
                    output = args[index + 1]
                    break
                if arg.startswith("/Fo") and len(arg) > 3:
                    output = arg[3:]
                    break
        if not output:
            raise ValueError(f"Compile command has no output: {row['file']}")
        key = str((directory / output).resolve())
        result[key] = {
            "source": file_key(row["file"], directory, repo),
            "directory": str(directory.resolve()),
        }
    return result


def summarize(records, dependencies, commands, build_dir, repo, single_build=False):
    objects = []
    for row in records:
        if Path(row["output"]).suffix not in {".o", ".obj"}:
            continue
        command = commands.get(str((Path(build_dir) / row["output"]).resolve()), {})
        objects.append({**row, "source": command.get("source")})
    fanout = {}
    stale = []
    for output, record in dependencies.items():
        if not record["valid"]:
            stale.append(output)
            continue
        for dependency in set(record["dependencies"]):
            key = file_key(dependency, build_dir, repo)
            fanout.setdefault(key, set()).add(output)
    # One command can declare multiple outputs; counting them as separate work inflates totals.
    unique = {(row["start_ms"], row["end_ms"], row["command_hash"]) for row in objects}
    return {
        "object_count": len(objects),
        "summed_compile_elapsed_ms": sum(end - start for start, end, _ in unique),
        "logged_span_ms": max((r["end_ms"] for r in records), default=0)
                          - min((r["start_ms"] for r in records), default=0)
                          if single_build else None,
        "single_build": single_build,
        "objects": objects,
        "slowest_objects": sorted(objects, key=lambda row: row["duration_ms"], reverse=True)[:10],
        "fanout": {key: len(value) for key, value in sorted(fanout.items())},
        "dependencies": {
            output: sorted({file_key(path, build_dir, repo) for path in row["dependencies"]})
            for output, row in dependencies.items() if row["valid"]
        },
        "stale_outputs": stale,
    }
