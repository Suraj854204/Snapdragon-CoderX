"""Repo-specific retrieval: team rules (.coderx-rules.md) and past human-approved findings. All local."""
import math
import re
from collections import Counter
from pathlib import Path

import history
from static_scanner import redact

MAX_CHARS = 800
_WORD = re.compile(r"[a-zA-Z]{3,}")


def _words(text: str) -> set:
    # split snake_case and camelCase so "run_query" matches "query"
    return {w.lower() for w in _WORD.findall(re.sub(r"([a-z])([A-Z])", r"\1 \2", text))}


def documents(root: str) -> list:
    docs = []
    rules = Path(root) / ".coderx-rules.md"
    if rules.is_file():
        docs += [p.strip() for p in re.split(r"\n\s*\n|\n(?=[-*#] )", rules.read_text(encoding="utf-8")) if p.strip()]
    docs += sorted({f"Past accepted finding in {r['file']}: {r['description']}"
                    for r in history.rows(root, "approved", 500)})
    return docs


def retrieve(query: str, docs: list, limit: int = 3) -> list:
    """Keyword overlap weighted by rarity; needs at least one shared word."""
    words = [_words(d) for d in docs]
    frequency = Counter(w for ws in words for w in ws)
    query_words = _words(query)
    scored = [(sum(math.log(1 + len(docs) / frequency[w]) for w in ws & query_words), d)
              for ws, d in zip(words, docs)]
    return [d for score, d in sorted(scored, key=lambda s: -s[0]) if score > 0][:limit]


def attach(root: str, hunks: list) -> None:
    docs = documents(root)
    for hunk in hunks:
        notes = retrieve(f"{hunk.file_path}\n{hunk.diff_text}", docs)
        if notes:
            text = redact("\n".join(notes))[:MAX_CHARS]
            hunk.context = f"{hunk.context}\nTeam notes:\n{text}".strip()
