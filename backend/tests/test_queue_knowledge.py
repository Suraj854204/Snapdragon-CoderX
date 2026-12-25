import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("CODERX_HOME", tempfile.mkdtemp())

import repo_knowledge  # noqa: E402
from diff_extractor import Hunk  # noqa: E402
from job_queue import JobQueue  # noqa: E402


def fail(_):
    raise RuntimeError("model down")


class QueueKnowledgeTests(unittest.TestCase):
    def test_retrieves_only_related_rules(self):
        root = tempfile.mkdtemp()
        Path(root, ".coderx-rules.md").write_text("- Database queries must use parameters\n- Buttons use the theme colour\n")
        hunk = Hunk("db.py", 1, "@@ -1 +1 @@\n+run_database_queries(sql)")
        repo_knowledge.attach(root, [hunk])
        self.assertIn("parameters", hunk.context)
        self.assertNotIn("theme", hunk.context)

    def test_retry_then_fail(self):
        queue = JobQueue(Path(tempfile.mkdtemp(), "j.db"))
        job = queue.add({})
        while queue.run_one(fail):
            pass
        self.assertEqual((queue.get(job)["status"], queue.get(job)["attempts"]), ("failed", 3))

    def test_interrupted_job_resumes_after_restart(self):
        path = Path(tempfile.mkdtemp(), "j.db")
        first = JobQueue(path)
        job = first.add({"n": 1})
        with first._db() as db:
            db.execute("UPDATE jobs SET status='running', attempts=1")
        second = JobQueue(path)
        second.recover()
        second.run_one(lambda payload: payload)
        self.assertEqual(second.get(job)["status"], "done")


if __name__ == "__main__":
    unittest.main()
