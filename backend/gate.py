"""Module 7: fast quality gate for pre-commit and CI (static rules only, no LLM)."""
import argparse
import sys

import policy
import static_scanner
from diff_extractor import get_diff, get_last_commit_diff, split_into_hunks
from pipeline_ext import repo_root


def run_gate(path: str, staged: bool) -> int:
    root = repo_root(path)
    rules = policy.load_policy(root)
    diff = get_diff(root, staged=True) if staged else get_last_commit_diff(root)
    findings = [f for h in split_into_hunks(diff) if not policy.is_ignored(h.file_path, rules)
                for f in static_scanner.scan_hunk(h) if f.category not in rules["disabled_rules"]]
    for f in findings:
        print(f"[{f.severity}] {f.file}:{f.line} {f.description}")
    blocked = policy.blocks(findings, rules)
    print(f"Gate {'FAILED' if blocked else 'passed'}: {len(findings)} finding(s), {len(blocked)} blocking")
    return 1 if blocked else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--staged", action="store_true")
    args = parser.parse_args()
    sys.exit(run_gate(args.repo, args.staged))
