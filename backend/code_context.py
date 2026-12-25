"""Cross-file context for Python: shows the model who calls the changed functions."""
import ast
import re
import subprocess
import warnings
from collections import defaultdict
from pathlib import Path

from static_scanner import redact

MAX_CHARS = 1500
_HEADER = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)")


def changed_lines(diff_text: str) -> set:
    lines, number = set(), 0
    for line in diff_text.splitlines():
        header = _HEADER.match(line)
        if header:
            number = int(header[1])
        elif line.startswith("-"):
            lines.add(number)
        elif not line.startswith("\\"):
            if line.startswith("+"):
                lines.add(number)
            number += 1
    return lines


def _parse(path: Path):
    try:
        source = path.read_text(encoding="utf-8")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            return ast.parse(source), source.splitlines()
    except (OSError, SyntaxError, ValueError):
        return None, []


def _call_name(node: ast.Call) -> str:
    return getattr(node.func, "id", getattr(node.func, "attr", ""))


def attach(root: str, hunks: list) -> None:
    """Fills hunk.context. Matching is by function name, so it can include unrelated namesakes."""
    targets = [h for h in hunks if h.file_path.endswith(".py")]
    if not targets:
        return
    listed = subprocess.run(["git", "-C", root, "ls-files", "-z", "*.py"], capture_output=True,
                            text=True, encoding="utf-8").stdout.split("\0")
    trees, calls = {}, defaultdict(list)
    for name in filter(None, listed[:2000]):
        tree, source = _parse(Path(root) / name)
        if not tree:
            continue
        trees[name] = tree
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                calls[_call_name(node)].append(f"{name}:{node.lineno}: {source[node.lineno - 1].strip()}")
    for hunk in targets:
        tree = trees.get(hunk.file_path)
        if not tree:
            continue
        lines = changed_lines(hunk.diff_text)
        names = [n.name for n in ast.walk(tree)
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                 and lines & set(range(n.lineno, n.end_lineno + 1))]
        found = [c for name in names for c in calls.get(name, [])]
        hunk.context = redact("\n".join(found))[:MAX_CHARS]
