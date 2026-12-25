"""Per-device tokens with roles, and an audit log.

  python access.py add "Suraj phone" reviewer
  python access.py list | revoke <name> | audit
"""
import hashlib
import os
import secrets
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

import auth

ROLES = ("viewer", "reviewer", "admin")


def _run(sql: str, args: tuple = ()) -> list:
    path = Path(os.environ.get("CODERX_HOME", Path.home() / ".coderx")) / "access.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS devices(name TEXT PRIMARY KEY, hash TEXT, role TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS audit(at REAL, actor TEXT, action TEXT, detail TEXT)")
        return db.execute(sql, args).fetchall()


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def add_device(name: str, role: str) -> str:
    if role not in ROLES:
        raise ValueError(f"role must be one of {ROLES}")
    token = secrets.token_urlsafe(24)
    _run("INSERT INTO devices VALUES(?,?,?)", (name, _hash(token), role))
    audit("cli", "device-added", f"{name} ({role})")
    return token


def revoke(name: str) -> None:
    _run("DELETE FROM devices WHERE name=?", (name,))
    audit("cli", "device-revoked", name)


def identify(token: str):
    """Returns (name, role), or None. The master pairing token acts as admin."""
    if not token:
        return None
    if auth.check_token(token):
        return ("master", "admin")
    rows = _run("SELECT name, role FROM devices WHERE hash=?", (_hash(token),))
    return tuple(rows[0]) if rows else None


def audit(actor: str, action: str, detail: str = "") -> None:
    _run("INSERT INTO audit VALUES(?,?,?,?)", (time.time(), actor, action, detail[:300]))


def audit_log(limit: int = 50) -> list:
    return _run("SELECT at, actor, action, detail FROM audit ORDER BY rowid DESC LIMIT ?", (limit,))


if __name__ == "__main__":
    command, rest = (sys.argv[1:2] or [""])[0], sys.argv[2:]
    if command == "add" and len(rest) == 2:
        print("Token (shown only once):", add_device(*rest))
    elif command == "revoke" and len(rest) == 1:
        revoke(rest[0])
    elif command == "list":
        print(*_run("SELECT name, role FROM devices"), sep="\n")
    elif command == "audit":
        print(*audit_log(), sep="\n")
    else:
        print(__doc__)
