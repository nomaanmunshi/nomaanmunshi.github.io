import json
import tempfile
import unittest
from pathlib import Path

from buildscope.unity_planner import cmake_literal, load_inputs, make_plan, render_cmake, write_plan


def inputs(sources, frequency):
    profile = {"schema_version": 1, "kind": "profile", "revision": "fixture-revision",
               "ninja": {"objects": [{"source": source} for source in sources]}}
    history = {"revision": "fixture-revision", "edit_frequency": frequency}
    return profile, history


class UnityPlannerTests(unittest.TestCase):
    def test_hot_sources_are_isolated_and_stable_sources_are_grouped(self):
        profile, history = inputs([f"src/{name}.cpp" for name in "abcde"],
                                  {f"src/{name}.cpp": count for name, count in zip("abcde", [20, 1, 1, 0, 0])})
        plan = make_plan(profile, history, batch_size=4)
        self.assertEqual(plan["standalone"], [{"source": "src/a.cpp", "reason": "high churn"}])
        self.assertEqual(plan["groups"][0]["sources"], [f"src/{name}.cpp" for name in "bcde"])

    def test_zero_churn_does_not_invent_hot_sources(self):
        profile, history = inputs(["a.cpp", "b.cpp"], {"a.cpp": 0, "b.cpp": 0})
        plan = make_plan(profile, history)
        self.assertEqual(plan["standalone"], [])
        self.assertEqual(len(plan["groups"]), 1)

    def test_missing_history_stays_standalone(self):
        profile, history = inputs(["a.cpp", "b.cpp"], {"a.cpp": 0})
        plan = make_plan(profile, history)
        self.assertIn({"source": "b.cpp", "reason": "missing history"}, plan["standalone"])

    def test_directories_are_not_mixed(self):
        sources = ["a/one.cpp", "a/two.cpp", "b/one.cpp", "b/two.cpp"]
        profile, history = inputs(sources, dict.fromkeys(sources, 0))
        plan = make_plan(profile, history)
        self.assertEqual([group["directory"] for group in plan["groups"]], ["a", "b"])

    def test_batch_bound_and_singleton_remainder(self):
        sources = [f"src/file_{number}.cpp" for number in range(9)]
        profile, history = inputs(sources, dict.fromkeys(sources, 0))
        plan = make_plan(profile, history, batch_size=4)
        self.assertEqual([len(group["sources"]) for group in plan["groups"]], [4, 4])
        self.assertEqual(plan["standalone"], [{"source": "src/file_8.cpp", "reason": "directory singleton"}])

    def test_duplicate_sources_are_partitioned_once(self):
        profile, history = inputs(["a.cpp", "a.cpp", "b.cpp"], {"a.cpp": 0, "b.cpp": 0})
        self.assertEqual(make_plan(profile, history)["source_count"], 2)

    def test_external_and_non_cpp_sources_are_not_included(self):
        profile, history = inputs(["/generated/a.cpp", "../outside.cpp", "a.c", "a.cpp"], {"a.cpp": 0})
        self.assertEqual(make_plan(profile, history)["source_count"], 1)

    def test_ties_have_deterministic_path_order(self):
        profile, history = inputs(["c.cpp", "b.cpp", "a.cpp"], {"a.cpp": 2, "b.cpp": 2, "c.cpp": 2})
        first = make_plan(profile, history, hot_fraction=0.2)
        profile["ninja"]["objects"].reverse()
        self.assertEqual(first, make_plan(profile, history, hot_fraction=0.2))
        self.assertEqual(first["standalone"][0]["source"], "a.cpp")

    def test_every_source_occurs_exactly_once(self):
        sources = [f"src/file_{number}.cpp" for number in range(30)]
        profile, history = inputs(sources, {source: index for index, source in enumerate(sources)})
        plan = make_plan(profile, history, batch_size=8)
        flattened = [source for group in plan["groups"] for source in group["sources"]]
        flattened.extend(row["source"] for row in plan["standalone"])
        self.assertEqual(sorted(flattened), sorted(sources))

    def test_invalid_parameters_and_counts_are_rejected(self):
        profile, history = inputs(["a.cpp"], {"a.cpp": 1})
        for options in [{"batch_size": 1}, {"hot_fraction": -0.1}, {"hot_fraction": 1.1}, {"hot_fraction": float("nan")}]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                make_plan(profile, history, **options)
        history["edit_frequency"]["a.cpp"] = -1
        with self.assertRaisesRegex(ValueError, "edit count"):
            make_plan(profile, history)

    def test_empty_or_mismatched_inputs_are_rejected(self):
        profile, history = inputs([], {})
        with self.assertRaisesRegex(ValueError, "no repository-relative"):
            make_plan(profile, history)
        history["revision"] = "other"
        with self.assertRaisesRegex(ValueError, "different commits"):
            make_plan(profile, history)

    def test_semicolon_paths_are_rejected(self):
        profile, history = inputs(["src/a;b.cpp"], {"src/a;b.cpp": 1})
        with self.assertRaisesRegex(ValueError, "source path"):
            make_plan(profile, history)

    def test_cmake_literals_do_not_expand_variables_or_close_early(self):
        self.assertEqual(cmake_literal("src/$value.cpp"), "[=[src/$value.cpp]=]")
        self.assertEqual(cmake_literal("src/]=].cpp"), "[==[src/]=].cpp]==]")

    def test_generated_cmake_uses_target_directory_without_absolute_source_paths(self):
        profile, history = inputs(["src/one.cpp", "src/two.cpp"], {"src/one.cpp": 0, "src/two.cpp": 0})
        text = render_cmake(make_plan(profile, history))
        self.assertIn('TARGET_DIRECTORY "${target}"', text)
        self.assertIn('UNITY_BUILD_MODE GROUP', text)
        self.assertNotIn('/workspace/', text)

    def test_csv_sidecar_and_output_manifest(self):
        profile, history = inputs(["a.cpp", "b.cpp"], {"a.cpp": 0, "b.cpp": 0})
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "profile.json").write_text(json.dumps(profile))
            (root / "churn.json").write_text(json.dumps({"schema_version": 1, "kind": "churn", "history": history}))
            loaded_profile, loaded_history = load_inputs(root / "profile.json", root / "churn.csv")
            plan = make_plan(loaded_profile, loaded_history)
            write_plan(root / "unity.cmake", plan)
            self.assertEqual(json.loads((root / "unity.json").read_text()), plan)
            with self.assertRaisesRegex(ValueError, "end with .cmake"):
                write_plan(root / "unity.txt", plan)
