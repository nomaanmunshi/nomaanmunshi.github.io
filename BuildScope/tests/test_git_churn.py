import csv
import tempfile
import unittest
from pathlib import Path

from buildscope.common import run
from buildscope.git_churn import analyze_history, rank_headers, write_csv


def commit(repo, message):
    run(["git", "add", "--all"], repo)
    run(["git", "-c", "user.name=BuildScope tests", "-c", "user.email=test@example.invalid",
         "-c", "commit.gpgsign=false", "commit", "--no-verify", "-qm", message], repo)


class GitChurnTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.repo = Path(self.directory.name) / "repo"
        self.repo.mkdir()
        run(["git", "init", "-q"], self.repo)
        (self.repo / "shared header.hpp").write_text("#pragma once\n")
        (self.repo / "main.cpp").write_text("int main() { return 0; }\n")
        commit(self.repo, "Add test fixture")
        (self.repo / "shared header.hpp").write_text("#pragma once\ninline int value() { return 2; }\n")
        commit(self.repo, "Change fixture header")

    def test_counts_edits_by_commit(self):
        result = analyze_history(self.repo, commits=10)
        self.assertEqual(result["analyzed_commits"], 2)
        self.assertEqual(result["edit_frequency"], {"main.cpp": 1, "shared header.hpp": 2})

    def test_commit_limit(self):
        result = analyze_history(self.repo, commits=1)
        self.assertEqual(result["analyzed_commits"], 1)
        self.assertEqual(result["edit_frequency"]["main.cpp"], 0)

    def test_nul_separation_preserves_newline_and_tab_in_paths(self):
        name = "header\nwith\ttab.hpp"
        (self.repo / name).write_text("#pragma once\n")
        commit(self.repo, "Add unusual fixture path")
        self.assertEqual(analyze_history(self.repo)["edit_frequency"][name], 1)

    def test_renamed_and_deleted_files(self):
        run(["git", "mv", "shared header.hpp", "renamed.hpp"], self.repo)
        (self.repo / "main.cpp").unlink()
        commit(self.repo, "Rename and remove fixture files")
        self.assertEqual(analyze_history(self.repo)["edit_frequency"], {"renamed.hpp": 1})

    def test_shallow_boundary_does_not_count_as_initial_addition(self):
        shallow = Path(self.directory.name) / "shallow"
        run(["git", "clone", "-q", "--depth=2", self.repo.as_uri(), shallow], self.repo)
        result = analyze_history(shallow)
        self.assertTrue(result["shallow_repository"])
        self.assertEqual(result["skipped_shallow_boundaries"], 1)
        self.assertEqual(result["analyzed_commits"], 1)
        self.assertEqual(result["edit_frequency"]["main.cpp"], 0)
        self.assertEqual(result["edit_frequency"]["shared header.hpp"], 1)

    def test_score_is_explicit_and_unobserved_cost_is_unknown(self):
        history = analyze_history(self.repo)
        profile = {"revision": history["revision"], "ninja": {"fanout": {"shared header.hpp": 4}},
                   "traces": {"headers": {"shared header.hpp": {"average_inclusive_ms": 3, "observed_objects": 2}}}}
        row = rank_headers(profile, history)[0]
        self.assertEqual(row["score_ms"], 24)
        profile["traces"]["headers"] = {}
        self.assertIsNone(rank_headers(profile, history)[0]["score_ms"])

    def test_revision_mismatch_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "different commits"):
            rank_headers({"revision": "one"}, {"revision": "two"})

    def test_csv_quotes_paths_and_leaves_unknown_values_empty(self):
        path = self.repo / "churn.csv"
        rows = [{"header": "include/a,b.hpp", "fanout": 2, "edit_frequency": 1,
                 "average_parse_ms": None, "observed_objects": 0, "score_ms": None}]
        write_csv(path, rows)
        with path.open(newline="") as handle:
            row = next(csv.DictReader(handle))
        self.assertEqual(row["header"], "include/a,b.hpp")
        self.assertEqual(row["score_ms"], "")

    def test_subdirectory_is_rejected(self):
        subdirectory = self.repo / "subdir"
        subdirectory.mkdir()
        with self.assertRaisesRegex(ValueError, "repository root"):
            analyze_history(subdirectory)
