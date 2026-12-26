import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from buildscope.commit_replay import replay, split_history
from buildscope.common import git_revision, run
from test_benchmark_integration import build_fixture
from test_git_churn import commit


COMPILER = os.environ.get("BUILDSCOPE_TEST_COMPILER", "clang++")
CCACHE = os.environ.get("BUILDSCOPE_TEST_CCACHE", "ccache")
AVAILABLE = all(shutil.which(tool) for tool in [COMPILER, CCACHE, "cmake", "ninja", "git"])


class HistoryWindowTests(unittest.TestCase):
    def test_requires_an_available_parent_before_the_window(self):
        with tempfile.TemporaryDirectory() as temporary:
            repo = build_fixture(Path(temporary))
            with self.assertRaisesRegex(ValueError, "first-parent commits"):
                split_history(repo, 1)


@unittest.skipUnless(AVAILABLE, "Replay integration requires Clang, ccache, CMake, Ninja, and Git")
class ReplayIntegrationTests(unittest.TestCase):
    def test_real_checkouts_use_training_history_before_evaluation(self):
        with tempfile.TemporaryDirectory(prefix="buildscope replay ") as temporary:
            root = Path(temporary)
            repo = build_fixture(root)
            training = git_revision(repo)
            for number in [1, 2]:
                path = repo / "hot.cpp"
                path.write_text(path.read_text() + f'\nstatic_assert(true, "actual test commit {number}");\n')
                commit(repo, f"Change replay fixture {number}")
            head = git_revision(repo)
            args = SimpleNamespace(repo=repo, work_dir=root / "work", out=root / "replay.json", target="probe",
                                   compiler=COMPILER, ccache=CCACHE, jobs=2, timeout=60, commits=2,
                                   training_commits=100, batch_size=4, cmake_arg=[], test_command="{build}/probe")
            with contextlib.redirect_stdout(io.StringIO()):
                result = replay(args)
            self.assertEqual(result["training_revision"], training)
            self.assertEqual(result["training_commits"], 1)
            self.assertEqual(result["evaluation_revisions"][-1], head)
            self.assertEqual(len(result["rows"]), 6)
            self.assertTrue(all(row["status"] == "ok" and row["verified"] for row in result["rows"]))
            self.assertEqual(git_revision(repo), head)
            self.assertEqual(run(["git", "status", "--porcelain"], repo), "")
