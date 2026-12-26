import json
import math
from collections import defaultdict
from pathlib import Path

from .common import file_key


def union_duration(intervals):
    end = None
    total = 0
    for start, stop in sorted(intervals):
        if end is None or start >= end:
            total += stop - start
        elif stop > end:
            total += stop - end
        end = max(end, stop) if end is not None else stop
    return total


def duration_events(events):
    pending = defaultdict(list)
    for event in events:
        phase = event.get("ph")
        if phase == "X":
            yield event
            continue
        if phase not in {"b", "e", "B", "E"}:
            continue
        group = (event.get("pid", 0), event.get("tid", 0))
        if phase in {"B", "E"}:
            key = ("sync", group)
        else:
            key = ("async", group, event.get("cat"), event.get("name"), event.get("id"))
        if phase in {"b", "B"}:
            pending[key].append(event)
        else:
            if not pending[key]:
                raise ValueError("Clang trace has an unmatched end event")
            begin = pending[key].pop()
            start, end = begin.get("ts"), event.get("ts")
            if not isinstance(start, (int, float)) or not isinstance(end, (int, float)):
                raise ValueError("Clang trace span has no numeric timestamp")
            yield {**begin, "ph": "X", "dur": end - start}
    if any(pending.values()):
        raise ValueError("Clang trace has an unmatched begin event")


def parse_trace(data, directory, repo):
    if not isinstance(data, dict) or not isinstance(data.get("traceEvents"), list):
        raise ValueError("Expected a Clang JSON trace with a traceEvents list")
    headers = defaultdict(float)
    intervals = defaultdict(list)
    # Clang versions use both complete events and begin/end pairs for header spans.
    for event in duration_events(data["traceEvents"]):
        if event.get("name", "").startswith("Total "):
            continue
        start, duration = event.get("ts"), event.get("dur")
        if not isinstance(start, (int, float)) or not isinstance(duration, (int, float)):
            raise ValueError("Trace event has no numeric timestamp or duration")
        if not math.isfinite(start) or not math.isfinite(duration) or start < 0 or duration < 0:
            raise ValueError("Trace event has an invalid timestamp or duration")
        name = event.get("name")
        group = (event.get("pid", 0), event.get("tid", 0))
        if name == "Source":
            detail = event.get("args", {}).get("detail")
            if detail:
                headers[file_key(detail, directory, repo)] += duration / 1000
        category = None
        if name in {"Frontend", "Backend", "ExecuteCompiler"}:
            category = name
        elif name in {"InstantiateClass", "InstantiateFunction"}:
            category = "templates"
        if category:
            intervals[(category, group)].append((start, start + duration))
    totals = defaultdict(float)
    for (category, _), spans in intervals.items():
        totals[category] += union_duration(spans) / 1000
    return {"header_inclusive_ms": dict(headers), "event_elapsed_ms": dict(totals)}


def collect_traces(objects, commands, build_dir, repo):
    headers = defaultdict(list)
    totals = defaultdict(float)
    files = []
    missing = []
    for obj in objects:
        output = (Path(build_dir) / obj["output"]).resolve()
        trace = output.with_suffix(".json")
        if not trace.is_file() or (output.is_file() and trace.stat().st_mtime_ns < output.stat().st_mtime_ns):
            missing.append(obj["output"])
            continue
        command = commands.get(str(output), {})
        parsed = parse_trace(
            json.loads(trace.read_text(encoding="utf-8")),
            command.get("directory", build_dir), repo,
        )
        files.append(file_key(trace, build_dir, repo))
        for path, duration in parsed["header_inclusive_ms"].items():
            headers[path].append(duration)
        for category, duration in parsed["event_elapsed_ms"].items():
            totals[category] += duration
    return {
        "trace_count": len(files), "files": files, "missing_objects": missing,
        "event_elapsed_ms": dict(totals),
        "headers": {
            path: {"inclusive_ms": sum(values), "observed_objects": len(values),
                   "average_inclusive_ms": sum(values) / len(values)}
            for path, values in sorted(headers.items())
        },
    }
