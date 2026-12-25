"""Module 2: deterministic offline secret and unsafe-code scanner (runs beside the LLM)."""
import re
from typing import List

import prompt_guard
from response_parser import Finding

# (rule id, severity, pattern, message, fix)
RULES = [
    ("secret-aws-key", "CRITICAL", r"\bAKIA[0-9A-Z]{16}\b", "AWS access key committed", "Revoke the key and load it from the environment"),
    ("secret-github-token", "CRITICAL", r"\bgh[pousr]_[A-Za-z0-9]{36,}\b", "GitHub token committed", "Revoke the token and use a secret store"),
    ("secret-private-key", "CRITICAL", r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", "Private key committed", "Remove it and rotate the key"),
    ("secret-hardcoded", "MAJOR", r"(?i)(?:password|passwd|secret|api[_-]?key|access[_-]?token)\b\s*[:=]\s*[\"'][^\"'\s]{8,}[\"']", "Hardcoded credential", "Read it from an environment variable"),
    ("tls-verify-disabled", "MAJOR", r"\bverify\s*=\s*False\b|rejectUnauthorized\s*:\s*false", "TLS certificate verification disabled", "Keep verification enabled"),
    ("shell-injection", "MAJOR", r"\bshell\s*=\s*True\b|\bos\.system\s*\(", "Shell execution that may allow command injection", "Pass an argument list without a shell"),
    ("unsafe-eval", "MAJOR", r"(?<![\w.])eval\s*\(", "eval() on dynamic input", "Use a safe parser instead"),
    ("unsafe-deserialize", "MAJOR", r"\bpickle\.loads?\s*\(", "Unsafe deserialization", "Use JSON or a safe loader"),
]
_COMPILED = [(r, s, re.compile(p), m, f) for r, s, p, m, f in RULES]
_HEADER = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)")


def scan_hunk(hunk) -> List[Finding]:
    """Scans only ADDED lines. The matched text is never copied into a finding."""
    found, line_no = [], hunk.start_line
    for line in hunk.diff_text.splitlines():
        header = _HEADER.match(line)
        if header:
            line_no = int(header[1])
            continue
        if line.startswith("-") or line.startswith("\\"):
            continue
        if line.startswith("+"):
            for rule, severity, regex, message, fix in _COMPILED:
                if regex.search(line[1:]):
                    found.append(Finding(severity=severity, file=hunk.file_path, line=line_no,
                                         description=f"[{rule}] {message}", fix=fix,
                                         category=rule, inference_path="static-rule"))
            if prompt_guard.INJECTION.search(line[1:]) and line.startswith("+"):
                found.append(Finding(severity="MAJOR", file=hunk.file_path, line=line_no,
                                     description="[prompt-injection] Text aimed at the AI reviewer", fix="Remove it and review this change by hand",
                                     category="prompt-injection", inference_path="static-rule"))
        line_no += 1
    if hunk.file_path in prompt_guard.PROTECTED_FILES:
        found.append(Finding(severity="MAJOR", file=hunk.file_path, line=hunk.start_line,
                             description="[review-config] This change alters how reviews are done", fix="Have a maintainer approve it",
                             category="review-config", inference_path="static-rule"))
    return found


def redact(text: str) -> str:
    """Masks anything secret-looking before text leaves the machine."""
    for rule, _, regex, _, _ in _COMPILED:
        if rule.startswith("secret-"):
            text = regex.sub("[REDACTED]", text or "")
    return text or ""
