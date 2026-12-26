import unittest

from buildscope.measurements import cache_delta, hook_text, summarize_rows


class MeasurementTests(unittest.TestCase):
    def test_cache_delta_uses_only_cacheable_requests(self):
        before = {"direct_cache_hit": 3, "preprocessed_cache_hit": 1, "cache_miss": 4}
        after = {"direct_cache_hit": 6, "preprocessed_cache_hit": 2, "cache_miss": 6, "unsupported_compiler_option": 1}
        result = cache_delta(before, after)
        self.assertEqual(result["hits"], 4)
        self.assertEqual(result["misses"], 2)
        self.assertAlmostEqual(result["hit_percent"], 100 * 4 / 6)
        self.assertIsNone(cache_delta({}, {})["hit_percent"])

    def test_reset_counters_are_rejected(self):
        with self.assertRaises(ValueError):
            cache_delta({"cache_miss": 2}, {"cache_miss": 1})

    def test_summary_excludes_failures_and_uses_nearest_rank_p95(self):
        rows = [{"configuration": "ccache", "scenario": "edit-cpp", "status": "ok", "seconds": t,
                 "cache": {"hits": 1, "misses": 1}} for t in [1, 2, 5]]
        rows.append({"configuration": "ccache", "scenario": "edit-cpp", "status": "failed", "seconds": 100})
        summary = summarize_rows(rows)[0]
        self.assertEqual(summary["median_seconds"], 2)
        self.assertEqual(summary["p95_seconds"], 5)
        self.assertEqual(summary["failures"], 1)
        self.assertEqual(summary["cache_hit_percent"], 50)

    def test_pch_is_explicit_and_unity_does_not_override_source_exclusions(self):
        with self.assertRaises(ValueError):
            hook_text("probe", "pch")
        text = hook_text("probe", "pch", pch_headers=["<vector>"])
        self.assertIn("target_precompile_headers", text)
        self.assertNotIn("-ftime-trace", text)
        self.assertNotIn("SKIP_UNITY_BUILD_INCLUSION OFF", hook_text("probe", "naive-unity"))
