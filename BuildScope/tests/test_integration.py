import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from buildscope.cli import main
from buildscope.common import read_json, run
from buildscope.runner import inspect_build, profile_build
from test_git_churn import commit


COMPILER = os.environ.get("BUILDSCOPE_TEST_COMPILER", "clang++")
TOOLS_AVAILABLE = all(shutil.which(tool) for tool in [COMPILER, "cmake", "ninja", "git"])


@unittest.skipUnless(TOOLS_AVAILABLE, "Integration tests require Clang, CMake, Ninja, and Git")
class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="buildscope integration ")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.repo = self.root / "source with spaces"
        self.repo.mkdir()
        run(["git", "init", "-q"], self.repo)
        (self.repo / "CMakeLists.txt").write_text(
            "cmake_minimum_required(VERSION 3.25)\nproject(probe LANGUAGES CXX)\n"
            'add_executable(probe main.cpp "twice number.cpp")\n'
            "enable_testing()\nadd_test(NAME arithmetic COMMAND probe)\n"
        )
        (self.repo / "number.hpp").write_text("#pragma once\nint twice(int number);\n")
        (self.repo / "main.cpp").write_text('#include "number.hpp"\n#include <vector>\nint main() { std::vector<int> values{3}; return twice(values.at(0)) == 6 ? 0 : 1; }\n')
        (self.repo / "twice number.cpp").write_text('#include "number.hpp"\nint twice(int number) { return number * 2; }\n')
        commit(self.repo, "Add arithmetic integration fixture")
        self.build = self.root / "build with spaces"

    def test_profile_inspect_churn_and_ctest(self):
        output = self.root / "profile.json"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            status = main(["profile", "--repo", str(self.repo), "--build-dir", str(self.build),
                           "--compiler", COMPILER, "--out", str(output)])
        self.assertEqual(status, 0)
        profile = read_json(output)
        self.assertEqual(profile["ninja"]["object_count"], 2)
        self.assertEqual(profile["traces"]["trace_count"], 2)
        self.assertEqual(profile["ninja"]["fanout"]["number.hpp"], 2)
        self.assertTrue(any(path.endswith("/vector") for path in profile["traces"]["headers"]))
        self.assertTrue(profile["ninja"]["single_build"])
        self.assertGreater(profile["build_wall_seconds"], 0)
        self.assertFalse(profile["tracked_changes"])
        run(["ctest", "--test-dir", self.build, "--output-on-failure"], self.repo)
        inspected = inspect_build(self.repo, self.build)
        self.assertIsNone(inspected["build_wall_seconds"])
        self.assertIsNone(inspected["ninja"]["logged_span_ms"])
        csv_path = self.root / "amplifiers.csv"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            status = main(["churn", "--repo", str(self.repo), "--profile", str(output), "--out", str(csv_path)])
        self.assertEqual(status, 0)
        self.assertTrue(csv_path.is_file())
        self.assertEqual(read_json(csv_path.with_suffix(".json"))["history"]["analyzed_commits"], 1)

    def test_nonempty_build_directory_is_preserved(self):
        self.build.mkdir()
        sentinel = self.build / "keep.txt"
        sentinel.write_text("keep this")
        with self.assertRaisesRegex(ValueError, "new or empty"):
            profile_build(self.repo, self.build, compiler=COMPILER)
        self.assertEqual(sentinel.read_text(), "keep this")

    def test_relative_compiler_path_is_resolved_before_changing_directory(self):
        compiler = str(Path(shutil.which(COMPILER)).absolute())
        with contextlib.chdir(self.root):
            relative = os.path.relpath(compiler, self.root)
            profile = profile_build(self.repo, self.build, compiler=relative)
        self.assertEqual(profile["ninja"]["object_count"], 2)
        self.assertIn(f"-DCMAKE_CXX_COMPILER={compiler}", profile["configure_command"])

    def test_failed_build_is_reported_with_log(self):
        (self.repo / "main.cpp").write_text("this is not valid C++\n")
        with self.assertRaisesRegex(RuntimeError, "Command failed"):
            profile_build(self.repo, self.build, compiler=COMPILER)
        self.assertTrue((self.build / "build.log").is_file())
        self.assertIn("error:", (self.build / "build.log").read_text())

    def test_inspect_accepts_gcc_without_traces(self):
        gcc = shutil.which("g++")
        if not gcc:
            self.skipTest("GCC is not installed")
        run(["cmake", "-S", self.repo, "-B", self.build, "-G", "Ninja",
             f"-DCMAKE_CXX_COMPILER={gcc}", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON"], self.repo)
        run(["ninja", "-C", self.build], self.repo)
        result = inspect_build(self.repo, self.build)
        self.assertEqual(result["traces"]["trace_count"], 0)
        self.assertEqual(len(result["traces"]["missing_objects"]), 2)

