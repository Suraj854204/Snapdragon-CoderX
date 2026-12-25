"""GitHub App: a check run on every PR, inline comments only after human approval.

Enable with CODERX_GITHUB_APP_ID, CODERX_GITHUB_PRIVATE_KEY_PATH and CODERX_WEBHOOK_SECRET.
Findings (not source files) are sent to GitHub.
"""
import os
import re
import time

import jwt
import requests

import pipeline_ext
from devlog import get_logger
from pr_publisher import _safe

log = get_logger(__name__)
API = "https://api.github.com"
_pending = {}  # review commit id -> PR details, for the comments after approval (in memory)


def enabled() -> bool:
    return bool(os.environ.get("CODERX_GITHUB_APP_ID"))


def _call(method: str, url: str, token: str, **kwargs):
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    headers.update(kwargs.pop("headers", {}))
    response = requests.request(method, API + url, headers=headers, timeout=20, **kwargs)
    response.raise_for_status()
    return response


def installation_token(installation_id: int) -> str:
    with open(os.environ["CODERX_GITHUB_PRIVATE_KEY_PATH"], encoding="utf-8") as fh:
        key = fh.read()
    now = int(time.time())
    app_jwt = jwt.encode({"iat": now - 60, "exp": now + 540, "iss": os.environ["CODERX_GITHUB_APP_ID"]},
                         key, algorithm="RS256")
    return _call("POST", f"/app/installations/{int(installation_id)}/access_tokens", app_jwt).json()["token"]


def parse_event(payload: dict):
    """Returns the fields we need, or None if this is not a reviewable App delivery."""
    try:
        info = {"repo": payload["repository"]["full_name"], "number": int(payload["pull_request"]["number"]),
                "sha": payload["pull_request"]["head"]["sha"], "installation": int(payload["installation"]["id"])}
    except (KeyError, TypeError, ValueError):
        return None
    ok = re.fullmatch(r"(?!\.\.?/)[\w.-]+/(?!\.\.?$)[\w.-]+", info["repo"]) and re.fullmatch(r"[0-9a-f]{40}", info["sha"])
    return info if ok and payload.get("action") in ("opened", "synchronize", "reopened") else None


def check_result(findings: list) -> dict:
    """Only deterministic rules can block a merge; model findings are advisory."""
    blocking = [f for f in findings if f.inference_path == "static-rule" and f.severity in ("CRITICAL", "MAJOR")]
    conclusion = "failure" if blocking else "neutral" if findings else "success"
    notes = [{"path": f.file, "start_line": max(1, f.line), "end_line": max(1, f.line),
              "annotation_level": "failure" if f in blocking else "warning",
              "message": _safe(f"{f.severity}: {f.description}")} for f in findings[:50]]
    return {"conclusion": conclusion, "output": {
        "title": f"{len(findings)} finding(s), {len(blocking)} blocking",
        "summary": "Rule findings can block. AI findings are suggestions awaiting human review.",
        "annotations": notes}}


def review_pr(info: dict, run_pipeline) -> dict:
    """run_pipeline(diff) -> summary. Errors propagate so the job is retried."""
    token = installation_token(info["installation"])
    repo = info["repo"]
    diff = _call("GET", f"/repos/{repo}/pulls/{info['number']}", token,
                 headers={"Accept": "application/vnd.github.v3.diff"}).text
    summary = run_pipeline(diff)
    findings = pipeline_ext.findings_for(summary["commit"])
    result = check_result(findings)
    _call("POST", f"/repos/{repo}/check-runs", token,
          json={"name": "CoderX", "head_sha": info["sha"], "status": "completed", **result})
    _pending[summary["commit"]] = info
    return {"conclusion": result["conclusion"], **summary}


def post_approved(commit_id: str, decisions: list) -> None:
    """Inline comments for findings a human approved. A posting failure never breaks the report."""
    info = _pending.get(commit_id)
    approved = [d.reviewed_finding.finding for d in decisions if d.decision == "approved"]
    if not info or not approved:
        return
    comments = [{"path": f.file, "line": max(1, f.line), "side": "RIGHT",
                 "body": _safe(f"**{f.severity}** {f.description} {f.fix}")} for f in approved]
    try:
        token = installation_token(info["installation"])
        url = f"/repos/{info['repo']}/pulls/{info['number']}/reviews"
        base = {"commit_id": info["sha"], "event": "COMMENT"}
        try:
            _call("POST", url, token, json={**base, "comments": comments})
        except requests.HTTPError:
            # GitHub rejects lines outside the diff, so fall back to one summary comment
            body = "\n".join(f"- `{c['path']}:{c['line']}` {c['body']}" for c in comments)
            _call("POST", url, token, json={**base, "body": body})
        del _pending[commit_id]
    except (requests.RequestException, OSError) as e:
        log.warning(f"Could not post PR comments: {e}")
