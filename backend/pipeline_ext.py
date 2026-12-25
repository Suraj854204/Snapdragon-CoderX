"""Glue between the modules and both review entrypoints (CLI and webhook)."""
import subprocess

import code_context
import exporters
import history
import metrics
import prompt_guard
import policy
import repo_knowledge
import static_scanner
from devlog import get_logger

log = get_logger(__name__)


def repo_root(path: str = ".") -> str:
    result = subprocess.run(["git", "-C", path, "rev-parse", "--show-toplevel"],
                            capture_output=True, text=True, encoding="utf-8")
    return result.stdout.strip() or path


_TRACKED = {}  # id(finding) -> (finding, fingerprint, repo root, commit id)


class ReviewContext:
    def __init__(self, path: str, commit_id: str):
        self.root = repo_root(path)
        self.commit_id = commit_id
        self.policy = policy.load_policy(self.root)
        self.tracked = {}  # finding object id -> (finding, fingerprint)
        self.exported = []

    def filter_hunks(self, hunks: list) -> list:
        kept = [h for h in hunks if h.file_path in prompt_guard.PROTECTED_FILES
                or not policy.is_ignored(h.file_path, self.policy)]
        code_context.attach(self.root, kept)
        repo_knowledge.attach(self.root, kept)
        return kept

    def enrich(self, hunk, findings: list) -> list:
        """Adds static findings, applies policy and drops previously withdrawn ones."""
        kept = []
        for f in findings + static_scanner.scan_hunk(hunk):
            protected = f.category in ("prompt-injection", "review-config")
            if not protected and f.category in self.policy["disabled_rules"]:
                continue
            fp = history.fingerprint(f, hunk.diff_text)
            if history.is_suppressed(self.root, fp):
                log.info(f"Suppressed earlier false positive at {f.file}:{f.line}")
                continue
            history.record(self.root, self.commit_id, f, fp)
            self.tracked[id(f)] = _TRACKED[id(f)] = (f, fp, self.root, self.commit_id)
            self.exported.append({"severity": f.severity, "category": f.category, "file": f.file,
                                  "line": f.line, "description": f.description, "fix": f.fix})
            metrics.inc("findings_total", severity=f.severity)
            kept.append(f)
        metrics.inc("hunks_total")
        return kept

    def export(self) -> None:
        exporters.write_exports(self.root, self.exported)


def start(path: str, commit_id: str) -> ReviewContext:
    return ReviewContext(path, commit_id)


def findings_for(commit_id: str) -> list:
    return [entry[0] for entry in _TRACKED.values() if entry[3] == commit_id]


def save_decisions(decisions: list) -> None:
    """Stores developer decisions. Auto-approvals are kept apart from human ones."""
    for d in decisions:
        entry = _TRACKED.get(id(d.reviewed_finding.finding))
        if not entry:
            continue
        status = "approved"
        if d.dev_comment.startswith("Auto-approved"):
            status = "auto"
        elif d.decision == "false_positive":
            status = "withdrawn" if d.llm_verdict == "WITHDRAWN" else "disputed"
        history.set_status(entry[2], entry[3], entry[1], status)
