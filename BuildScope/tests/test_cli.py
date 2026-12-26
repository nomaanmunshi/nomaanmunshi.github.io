import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from buildscope.cli import main


class CliErrorTests(unittest.TestCase):
    def test_missing_profile_returns_error_without_traceback(self):
        with tempfile.TemporaryDirectory() as temporary:
            error = io.StringIO()
            with contextlib.redirect_stderr(error):
                result = main(["churn", "--repo", temporary, "--profile", str(Path(temporary) / "missing.json"),
                               "--out", str(Path(temporary) / "out.json")])
            self.assertEqual(result, 1)
            self.assertNotIn("Traceback", error.getvalue())

    def test_invalid_integer_is_rejected_by_cli(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            main(["churn", "--repo", ".", "--profile", "profile.json", "--out", "out.json", "--commits", "0"])
        self.assertEqual(caught.exception.code, 2)

