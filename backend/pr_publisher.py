"""Module 6: post human-approved findings to a GitHub PR (manual command, redacted, no code)."""
import argparse
import os
import re

import requests

import history
from pipeline_ext import repo_root
from static_scanner import redact


def _safe(text: str) -> str:
    return redact(text).replace("@", "@\u200b").replace("`", "'")


def build_comment(findings: list) -> str:
    lines = ["## CoderX review (approved by a developer)", ""]
    lines += [f"- **{f['severity']}** `{f['file']}:{f['line']}` {_safe(f['description'])}"
              + (f" Fix: {_safe(f['fix'])}" if f["fix"] else "") for f in findings]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", help="owner/name")
    parser.add_argument("pr", type=int)
    parser.add_argument("--commit", required=True, help="commit id shown in the review (PR-xxxxxxx for webhook runs)")
    parser.add_argument("--path", default=".", help="local repo that was reviewed")
    parser.add_argument("--post", action="store_true", help="actually post; default only previews")
    args = parser.parse_args()
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repository):
        parser.error("repository must look like owner/name")
    findings = [f for f in history.rows(repo_root(args.path), "approved", 1000)
                if f["commit_id"].startswith(args.commit)]
    if not findings:
        raise SystemExit("No human-approved findings for that commit.")
    body = build_comment(findings)
    print(body)
    if args.post:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("Set GITHUB_TOKEN first.")
        requests.post(f"https://api.github.com/repos/{args.repository}/issues/{args.pr}/comments",
                      json={"body": body}, timeout=15,
                      headers={"Authorization": f"Bearer {token}"}).raise_for_status()
        print("Posted.")


if __name__ == "__main__":
    main()
