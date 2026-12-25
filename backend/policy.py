"""Module 3: per-repository policy from .coderx.json."""
import json
from fnmatch import fnmatch
from pathlib import Path

SEVERITY_RANK = {"SUGGESTION": 0, "MINOR": 1, "MAJOR": 2, "CRITICAL": 3}
DEFAULTS = {"ignore_paths": [], "disabled_rules": [], "fail_on": "CRITICAL"}


def load_policy(root: str) -> dict:
    policy = dict(DEFAULTS)
    path = Path(root) / ".coderx.json"
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
        policy.update({k: v for k, v in data.items() if k in DEFAULTS})
    if policy["fail_on"] not in SEVERITY_RANK:
        raise ValueError(f"fail_on must be one of {list(SEVERITY_RANK)}")
    return policy


def is_ignored(file_path: str, policy: dict) -> bool:
    return any(fnmatch(file_path, pattern) for pattern in policy["ignore_paths"])


def blocks(findings, policy: dict) -> list:
    threshold = SEVERITY_RANK[policy["fail_on"]]
    return [f for f in findings if SEVERITY_RANK.get(f.severity, 0) >= threshold]
