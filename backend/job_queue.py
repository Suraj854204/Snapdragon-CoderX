"""Persistent review queue (SQLite): survives restarts and retries failures.

One worker only, because review_session holds a single review at a time.
"""
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

from devlog import get_logger

log = get_logger(__name__)
MAX_ATTEMPTS = 3


class JobQueue:
    def __init__(self, path=None):
        self.path = Path(path or Path(os.environ.get("CODERX_HOME", Path.home() / ".coderx")) / "jobs.db")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._wake = threading.Event()
        self._thread = None
        with self._db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT,
                status TEXT DEFAULT 'queued', attempts INTEGER DEFAULT 0, result TEXT, created_at REAL)""")

    def _db(self):
        return sqlite3.connect(self.path, timeout=10)

    def add(self, payload: dict) -> int:
        with self._db() as db:
            job_id = db.execute("INSERT INTO jobs(payload, created_at) VALUES(?, ?)",
                                (json.dumps(payload), time.time())).lastrowid
        self._wake.set()
        return job_id

    def get(self, job_id: int):
        with self._db() as db:
            row = db.execute("SELECT status, attempts, result FROM jobs WHERE id=?", (job_id,)).fetchone()
        return None if row is None else {"id": job_id, "status": row[0], "attempts": row[1], "result": row[2]}

    def recover(self) -> None:
        """Re-queues jobs interrupted by a crash or restart."""
        with self._db() as db:
            db.execute("UPDATE jobs SET status = CASE WHEN attempts >= ? THEN 'failed' ELSE 'queued' END "
                       "WHERE status='running'", (MAX_ATTEMPTS,))

    def run_one(self, handler) -> bool:
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT id, payload, attempts FROM jobs WHERE status='queued' ORDER BY id").fetchone()
            if row is None:
                return False
            job_id, payload, attempts = row
            db.execute("UPDATE jobs SET status='running', attempts=? WHERE id=?", (attempts + 1, job_id))
        try:
            status, result = "done", json.dumps(handler(json.loads(payload)), default=str)
        except Exception as e:  # noqa: BLE001 - a bad job must not stop the worker
            status = "queued" if attempts + 1 < MAX_ATTEMPTS else "failed"
            result = str(e)
            log.warning(f"Job {job_id} attempt {attempts + 1} failed: {e}")
        with self._db() as db:
            db.execute("UPDATE jobs SET status=?, result=? WHERE id=?", (status, result, job_id))
        return True

    def start(self, handler, retry_delay: float = 5.0) -> None:
        if self._thread:
            return
        self.recover()

        def loop():
            while True:
                if not self.run_one(handler):
                    self._wake.wait(retry_delay)
                    self._wake.clear()
                elif self._last_failed():
                    time.sleep(retry_delay)

        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()

    def _last_failed(self) -> bool:
        with self._db() as db:
            return db.execute("SELECT 1 FROM jobs WHERE status='queued' AND attempts > 0").fetchone() is not None
