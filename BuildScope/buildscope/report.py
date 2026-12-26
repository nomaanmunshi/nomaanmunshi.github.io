import json
from pathlib import Path

from .common import read_json
from .measurements import summarize_rows


def load_result(path, kind):
    result = read_json(path)
    if result.get("kind") != kind or result.get("schema_version") != 1:
        raise ValueError(f"Expected a BuildScope v1 {kind} result")
    if not isinstance(result.get("rows"), list):
        raise ValueError("Measurement result has no rows list")
    result["summary"] = summarize_rows(result["rows"])
    return result


def write_report(input_path, output_path, replay_path=None, churn_path=None):
    benchmark = load_result(input_path, "benchmark")
    replay = load_result(replay_path, "replay") if replay_path else None
    churn = read_json(churn_path) if churn_path else None
    if churn and (churn.get("kind") != "churn" or churn.get("schema_version") != 1):
        raise ValueError("Expected a BuildScope v1 churn result")
    payload = {"benchmark": benchmark, "replay": replay, "churn": churn}
    data = json.dumps(payload, allow_nan=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    assets = Path(__file__).parent / "assets"
    template = (assets / "report.html").read_text(encoding="utf-8")
    html = template.replace("__STYLE__", (assets / "report.css").read_text(encoding="utf-8"))
    html = html.replace("__SCRIPT__", (assets / "report.js").read_text(encoding="utf-8"))
    html = html.replace("__DATA__", data)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    return output_path
