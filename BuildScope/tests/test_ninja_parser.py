import json
import tempfile
import unittest
from pathlib import Path

from buildscope.ninja_parser import compile_commands, parse_deps, parse_log, summarize


class NinjaParserTests(unittest.TestCase):
    def test_latest_record_per_output(self):
        rows = parse_log("# ninja log v5\n0\t50\t1\ta.o\thash\n0\t8\t2\ta.o\thash\n")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["duration_ms"], 8)

    def test_v6_and_paths_with_spaces(self):
        rows = parse_log("# ninja log v6\n3\t12\t0\tobject with spaces.obj\tabcd\n")
        self.assertEqual(rows[0]["output"], "object with spaces.obj")

    def test_v7(self):
        rows = parse_log("# ninja log v7\n1\t10\t123456789\ta.o\thash\n")
        self.assertEqual(rows[0]["duration_ms"], 9)

    def test_empty_log(self):
        self.assertEqual(parse_log("# ninja log v5\n"), [])

    def test_rejects_unknown_log_version(self):
        with self.assertRaises(ValueError):
            parse_log("# ninja log v99\n")

    def test_rejects_partial_record_and_negative_duration(self):
        for line in ["1\t2", "20\t10\t0\ta.o\thash", "-1\t5\t0\ta.o\thash", "x\t2\t0\ta.o\thash"]:
            with self.subTest(line=line), self.assertRaises(ValueError):
                parse_log("# ninja log v5\n" + line)

    def test_valid_and_stale_dependencies(self):
        data = parse_deps(
            "a.o: #deps 2, deps mtime 123 (VALID)\n"
            "    ../source.cpp\n    ../include/shared header.hpp\n\n"
            "b.o: #deps 1, deps mtime 0 (STALE)\n    old.hpp\n"
        )
        self.assertEqual(data["a.o"]["dependencies"][1], "../include/shared header.hpp")
        self.assertFalse(data["b.o"]["valid"])

    def test_rejects_truncated_dependencies(self):
        with self.assertRaisesRegex(ValueError, "count mismatch"):
            parse_deps("a.o: #deps 2, deps mtime 0 (VALID)\n    a.cpp\n")

    def test_rejects_malformed_dependencies(self):
        with self.assertRaises(ValueError):
            parse_deps("unexpected output\n")

    def test_empty_dependencies(self):
        self.assertEqual(parse_deps(""), {})

    def test_fanout_counts_objects_and_skips_stale_entries(self):
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary)
            deps = {
                "a.o": {"dependencies": ["../shared.hpp", "../shared.hpp"], "valid": True},
                "b.o": {"dependencies": ["../shared.hpp"], "valid": True},
                "c.o": {"dependencies": ["../shared.hpp"], "valid": False},
            }
            result = summarize([], deps, {}, repo / "build", repo)
            self.assertEqual(result["fanout"]["shared.hpp"], 2)
            self.assertEqual(result["stale_outputs"], ["c.o"])
            self.assertIsNone(result["logged_span_ms"])

    def test_multiple_outputs_do_not_inflate_summed_time(self):
        rows = parse_log("# ninja log v5\n0\t30\t0\ta.o\tsame\n0\t30\t0\tb.o\tsame\n")
        result = summarize(rows, {}, {}, ".", ".", single_build=True)
        self.assertEqual(result["summed_compile_elapsed_ms"], 30)
        self.assertEqual(result["logged_span_ms"], 30)

    def test_compile_database_arguments_and_shell_command(self):
        with tempfile.TemporaryDirectory(prefix="buildscope space ") as temporary:
            repo = Path(temporary)
            rows = [
                {"directory": temporary, "file": "one.cpp", "arguments": ["clang++", "-c", "one.cpp", "-o", "obj/one.o"]},
                {"directory": temporary, "file": "two file.cpp", "command": "clang++ -c 'two file.cpp' -o 'obj/two file.o'"},
            ]
            path = repo / "compile_commands.json"
            path.write_text(json.dumps(rows))
            result = compile_commands(path, repo)
            self.assertEqual(result[str(repo / "obj/two file.o")]["source"], "two file.cpp")
            self.assertEqual(len(result), 2)

    def test_compile_database_requires_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "compile_commands.json"
            path.write_text(json.dumps([{"directory": temporary, "file": "a.cpp", "arguments": ["clang++", "-c", "a.cpp"]}]))
            with self.assertRaisesRegex(ValueError, "no output"):
                compile_commands(path, temporary)
