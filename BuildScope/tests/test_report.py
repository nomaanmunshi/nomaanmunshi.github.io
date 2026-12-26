import json
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from buildscope.common import save_json
from buildscope.report import write_report


class ScriptCollector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.external_scripts = []
        self.in_payload = False
        self.payload = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script":
            if "src" in attrs:
                self.external_scripts.append(attrs["src"])
            self.in_payload = attrs.get("id") == "report-data"

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_payload = False

    def handle_data(self, text):
        if self.in_payload:
            self.payload += text


class ReportTests(unittest.TestCase):
    def test_self_contained_report_preserves_data_and_escapes_script_endings(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            attack = '</script><img src=x onerror=alert(1)>'
            fixture = {"kind": "benchmark", "schema_version": 1, "target": attack,
                       "rows": [{"configuration": "baseline", "scenario": "cold-clean", "status": "ok", "seconds": 1.25}]}
            save_json(root / "input.json", fixture)
            output = write_report(root / "input.json", root / "report.html")
            html = output.read_text()
            parsed = ScriptCollector()
            parsed.feed(html)
            payload = json.loads(parsed.payload)
            self.assertEqual(payload["benchmark"]["target"], attack)
            self.assertEqual(payload["benchmark"]["summary"][0]["median_seconds"], 1.25)
            self.assertEqual(parsed.external_scripts, [])
            self.assertNotIn(attack, html)
            self.assertNotIn("__DATA__", html)

    def test_invalid_result_kind_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "input.json"
            save_json(path, {"kind": "profile", "schema_version": 1})
            with self.assertRaisesRegex(ValueError, "benchmark"):
                write_report(path, path.with_suffix(".html"))
