"""Module 5: SARIF 2.1.0 (GitHub code scanning, other tools) and editor JSON export."""
import json
from pathlib import Path

_LEVEL = {"CRITICAL": "error", "MAJOR": "error", "MINOR": "warning", "SUGGESTION": "note"}


def to_sarif(findings: list) -> dict:
    results = [{
        "ruleId": f["category"] or "general",
        "level": _LEVEL.get(f["severity"], "warning"),
        "message": {"text": f["description"] + (f" Fix: {f['fix']}" if f["fix"] else "")},
        "locations": [{"physicalLocation": {"artifactLocation": {"uri": f["file"]},
                                            "region": {"startLine": max(1, f["line"])}}}],
    } for f in findings]
    rules = [{"id": i} for i in sorted({r["ruleId"] for r in results})]
    return {"version": "2.1.0", "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
            "runs": [{"tool": {"driver": {"name": "CoderX", "rules": rules}}, "results": results}]}


def write_exports(root: str, findings: list) -> Path:
    out = Path(root) / ".coderx"
    out.mkdir(exist_ok=True)
    (out / ".gitignore").write_text("*\n")
    (out / "findings.json").write_text(json.dumps(findings, indent=2), encoding="utf-8")
    (out / "findings.sarif").write_text(json.dumps(to_sarif(findings), indent=2), encoding="utf-8")
    return out
