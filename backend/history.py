"""Module 4: review history and false-positive memory (SQLite, stores no source code)."""
import hashlib
import os
import sqlite3
import time
from pathlib import Path


def _connect():
    path = Path(os.environ.get("CODERX_HOME", Path.home() / ".coderx")) / "history.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS findings(
        repo TEXT, commit_id TEXT, fingerprint TEXT, severity TEXT, category TEXT, file TEXT,
        line INTEGER, description TEXT, fix TEXT, status TEXT DEFAULT 'open', created_at REAL,
        PRIMARY KEY(repo, commit_id, fingerprint))""")
    return conn


def fingerprint(finding, diff_text: str) -> str:
    """Changes whenever the reviewed code changes, so an old dismissal never hides new code."""
    body = "\n".join(l for l in diff_text.splitlines() if not l.startswith("@@"))
    key = f"{finding.file}|{finding.category}|{finding.severity}|{finding.description}|{body}"
    return hashlib.sha256(key.encode()).hexdigest()


def is_suppressed(repo: str, fp: str) -> bool:
    with _connect() as conn:
        return conn.execute("SELECT 1 FROM findings WHERE repo=? AND fingerprint=? AND status='withdrawn'",
                            (repo, fp)).fetchone() is not None


def record(repo: str, commit_id: str, finding, fp: str) -> None:
    with _connect() as conn:
        conn.execute("INSERT OR IGNORE INTO findings(repo,commit_id,fingerprint,severity,category,file,line,"
                     "description,fix,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                     (repo, commit_id, fp, finding.severity, finding.category, finding.file, finding.line,
                      finding.description, finding.fix, time.time()))


def set_status(repo: str, commit_id: str, fp: str, status: str) -> None:
    with _connect() as conn:
        conn.execute("UPDATE findings SET status=? WHERE repo=? AND commit_id=? AND fingerprint=?",
                     (status, repo, commit_id, fp))


def rows(repo: str = None, status: str = None, limit: int = 200) -> list:
    where, args = [], []
    for column, value in (("repo", repo), ("status", status)):
        if value:
            where.append(f"{column}=?")
            args.append(value)
    sql = "SELECT * FROM findings" + (" WHERE " + " AND ".join(where) if where else "")
    with _connect() as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY created_at DESC LIMIT ?", (*args, limit))]


def stats() -> dict:
    with _connect() as conn:
        count = lambda col: dict(conn.execute(f"SELECT {col}, COUNT(*) FROM findings GROUP BY {col}").fetchall())
        return {"by_severity": count("severity"), "by_status": count("status"), "by_file": count("file")}
