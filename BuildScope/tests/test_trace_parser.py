import json
import os
import tempfile
import unittest
from pathlib import Path

from buildscope.trace_parser import collect_traces, parse_trace, union_duration


def event(name, start, duration, detail=None, thread=1):
    return {"name": name, "ph": "X", "ts": start, "dur": duration, "tid": thread,
            "args": {"detail": detail} if detail else {}}


class TraceParserTests(unittest.TestCase):
    def test_async_source_pairs_preserve_header_name(self):
        events = [
            {"ph": "b", "ts": 100, "pid": 1, "tid": 1, "id": 0, "cat": "Source", "name": "Source", "args": {"detail": "shared.hpp"}},
            {"ph": "e", "ts": 2100, "pid": 1, "tid": 1, "id": 0, "cat": "Source", "name": "Source"},
        ]
        result = parse_trace({"traceEvents": events}, ".", ".")
        self.assertEqual(result["header_inclusive_ms"]["shared.hpp"], 2)

    def test_sync_begin_end_pairs(self):
        events = [{"ph": "B", "ts": 0, "name": "Frontend"}, {"ph": "E", "ts": 5000}]
        self.assertEqual(parse_trace({"traceEvents": events}, ".", ".")["event_elapsed_ms"]["Frontend"], 5)

    def test_parent_source_can_be_emitted_after_child(self):
        events = [
            {"ph": "b", "ts": 1000, "id": 0, "name": "Source", "args": {"detail": "child.hpp"}},
            {"ph": "e", "ts": 2000, "id": 0, "name": "Source"},
            {"ph": "b", "ts": 0, "id": 0, "name": "Source", "args": {"detail": "parent.hpp"}},
            {"ph": "e", "ts": 3000, "id": 0, "name": "Source"},
        ]
        result = parse_trace({"traceEvents": events}, ".", ".")
        self.assertEqual(result["header_inclusive_ms"], {"child.hpp": 1, "parent.hpp": 3})

    def test_unmatched_spans_are_rejected(self):
        for phase in ["b", "e", "B", "E"]:
            with self.subTest(phase=phase), self.assertRaisesRegex(ValueError, "unmatched"):
                parse_trace({"traceEvents": [{"ph": phase, "ts": 0, "name": "Source"}]}, ".", ".")

    def test_interval_union_handles_nested_and_disjoint_events(self):
        self.assertEqual(union_duration([(0, 10), (2, 5), (8, 15), (20, 25)]), 20)
        self.assertEqual(union_duration([]), 0)

    def test_header_cost_is_inclusive_and_totals_are_not_duplicated(self):
        data = {"traceEvents": [
            event("Source", 0, 10000, "outer.hpp"), event("Source", 1000, 3000, "inner.hpp"),
            event("Total Source", 0, 10000), event("Frontend", 0, 15000),
            event("Total Frontend", 0, 15000),
        ]}
        with tempfile.TemporaryDirectory() as repo:
            result = parse_trace(data, repo, repo)
        self.assertEqual(result["header_inclusive_ms"], {"outer.hpp": 10.0, "inner.hpp": 3.0})
        self.assertEqual(result["event_elapsed_ms"]["Frontend"], 15)

    def test_nested_template_events_are_counted_once_per_thread(self):
        data = {"traceEvents": [event("InstantiateClass", 0, 1000), event("InstantiateFunction", 200, 300)]}
        self.assertEqual(parse_trace(data, ".", ".")["event_elapsed_ms"]["templates"], 1)

    def test_parallel_threads_are_kept_separate(self):
        data = {"traceEvents": [event("Backend", 0, 1000, thread=1), event("Backend", 0, 1000, thread=2)]}
        self.assertEqual(parse_trace(data, ".", ".")["event_elapsed_ms"]["Backend"], 2)

    def test_non_duration_metadata_is_ignored(self):
        result = parse_trace({"traceEvents": [{"ph": "M", "name": "process_name"}]}, ".", ".")
        self.assertEqual(result["header_inclusive_ms"], {})

    def test_rejects_non_trace_json(self):
        for data in [{}, [], {"traceEvents": None}]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                parse_trace(data, ".", ".")

    def test_rejects_invalid_duration(self):
        for duration in [-1, None, float("nan"), float("inf")]:
            with self.subTest(duration=duration), self.assertRaises(ValueError):
                parse_trace({"traceEvents": [event("Source", 0, duration)]}, ".", ".")

    def test_external_paths_remain_absolute(self):
        with tempfile.TemporaryDirectory() as repo:
            result = parse_trace({"traceEvents": [event("Source", 0, 1000, "/usr/include/vector")]}, repo, repo)
            self.assertIn("/usr/include/vector", result["header_inclusive_ms"])

    def test_collection_only_reads_object_associated_traces(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "a.json").write_text(json.dumps({"traceEvents": [event("Source", 0, 2000, "shared.hpp")]}))
            (root / "unrelated.json").write_text("not a trace")
            result = collect_traces([{"output": "a.o"}, {"output": "b.o"}], {}, root, root)
            self.assertEqual(result["trace_count"], 1)
            self.assertEqual(result["missing_objects"], ["b.o"])
            self.assertEqual(result["headers"]["shared.hpp"]["average_inclusive_ms"], 2)

    def test_trace_older_than_object_is_not_used(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            trace = root / "a.json"
            trace.write_text('{"traceEvents": []}')
            (root / "a.o").touch()
            os.utime(trace, ns=(1000000000, 1000000000))
            result = collect_traces([{"output": "a.o"}], {}, root, root)
            self.assertEqual(result["missing_objects"], ["a.o"])
