import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from buildscope.benchmark import benchmark
from buildscope.common import git_revision, run
from buildscope.unity_planner import make_plan, write_plan
from test_git_churn import commit


COMPILER = os.environ.get("BUILDSCOPE_TEST_COMPILER", "clang++")
CCACHE = os.environ.get("BUILDSCOPE_TEST_CCACHE", "ccache")
AVAILABLE = all(shutil.which(tool) for tool in [COMPILER, CCACHE, "cmake", "ninja", "git"])


def build_fixture(root):
    repo = root / "input repository"
    repo.mkdir()
    run(["git", "init", "-q"], repo)
    (repo / "CMakeLists.txt").write_text('cmake_minimum_required(VERSION 3.25)\nproject(probe LANGUAGES CXX)\nadd_executable(probe main.cpp one.cpp two.cpp hot.cpp)\n')
    (repo / "values.hpp").write_text("#pragma once\nint one(); int two(); int hot();\n")
    (repo / "main.cpp").write_text('#include "values.hpp"\nint main() { return one() + two() + hot() == 6 ? 0 : 1; }\n')
    for name, value in [("one", 1), ("two", 2), ("hot", 3)]:
        (repo / f"{name}.cpp").write_text(f'#include "values.hpp"\nint {name}() {{ return {value}; }}\n')
    commit(repo, "Add isolated build test fixture")
    return repo


@unittest.skipUnless(AVAILABLE, "Benchmark integration requires Clang, ccache, CMake, Ninja, and Git")
class BenchmarkIntegrationTests(unittest.TestCase):
    def test_real_cache_hits_probes_and_source_preservation(self):
        with tempfile.TemporaryDirectory(prefix="buildscope benchmark ") as temporary:
            root = Path(temporary)
            repo = build_fixture(root)
            revision = git_revision(repo)
            sources = ["main.cpp", "one.cpp", "two.cpp", "hot.cpp"]
            inventory = {"revision": revision, "ninja": {"objects": [{"source": path} for path in sources]}}
            plan = make_plan(inventory, {"revision": revision, "edit_frequency": dict.fromkeys(sources, 0)})
            write_plan(root / "unity.cmake", plan)
            sentinel = root / "unrelated-cache"
            sentinel.write_text("keep")
            original = (repo / "hot.cpp").read_bytes()
            args = SimpleNamespace(repo=repo, work_dir=root / "work", out=root / "results.json", target="probe",
                                   unity_plan=root / "unity.cmake", compiler=COMPILER, ccache=CCACHE, jobs=2,
                                   timeout=60, repeats=1, cpp="hot.cpp", header="values.hpp", pch_header=["<vector>"],
                                   cmake_arg=[], test_command="{build}/probe")
            with contextlib.redirect_stdout(io.StringIO()):
                result = benchmark(args)
            self.assertEqual(len(result["rows"]), 25)
            self.assertTrue(all(row["status"] == "ok" for row in result["rows"]))
            self.assertEqual((repo / "hot.cpp").read_bytes(), original)
            self.assertEqual(sentinel.read_text(), "keep")
            self.assertEqual(run(["git", "status", "--porcelain"], repo), "")
            for mode in ["ccache", "naive-unity", "churn-unity"]:
                warm = next(row for row in result["rows"] if row["configuration"] == mode and row["scenario"] == "warm-clean")
                edit = next(row for row in result["rows"] if row["configuration"] == mode and row["scenario"] == "edit-cpp")
                self.assertGreater(warm["cache"]["hits"], 0)
                self.assertGreater(edit["cache"]["misses"], 0)
            self.assertTrue(all(row["compile_jobs"] == 0 for row in result["rows"] if row["scenario"] == "no-op"))
