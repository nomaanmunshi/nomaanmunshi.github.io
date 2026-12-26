import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path


MEASURE = runpy.run_path(str(Path(__file__).resolve().parents[1] / "benchmarks/run_catch2.py"))["measure"]


class RepeatScriptTests(unittest.TestCase):
    def test_completed_measurement_keeps_failure_exit_for_later_reporting(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "result.json"
            code = f"from pathlib import Path; Path({str(output)!r}).write_text({json.dumps({'complete': True})!r}); raise SystemExit(1)"
            self.assertEqual(MEASURE([sys.executable, "-c", code], output), 1)

    def test_incomplete_measurement_stops_the_repeat_script(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "result.json"
            code = f"from pathlib import Path; Path({str(output)!r}).write_text({json.dumps({'complete': False})!r}); raise SystemExit(1)"
            with self.assertRaisesRegex(RuntimeError, "before completion"):
                MEASURE([sys.executable, "-c", code], output)
