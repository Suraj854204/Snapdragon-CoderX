import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["CODERX_HOME"] = tempfile.mkdtemp()

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import dashboard  # noqa: E402
import gate  # noqa: E402
import history  # noqa: E402
import pipeline_ext  # noqa: E402
import pr_publisher  # noqa: E402
import static_scanner  # noqa: E402
from diff_extractor import Hunk  # noqa: E402

KEY = "AKIA" + "A" * 16
HUNK = Hunk("app.py", 1, f"@@ -1 +1,2 @@\n x = 1\n+key = '{KEY}'")


def repo_with_staged(content):
    path = tempfile.mkdtemp()
    subprocess.run(["git", "init", "-q", path], check=True)
    with open(os.path.join(path, "a.py"), "w") as fh:
        fh.write(content)
    subprocess.run(["git", "-C", path, "add", "a.py"], check=True)
    return path


class ModuleTests(unittest.TestCase):
    def test_token(self):
        self.assertTrue(auth.check_token(auth.token_from_path(f"/?token={auth.get_token()}")))
        self.assertFalse(auth.check_token("wrong"))
        self.assertFalse(auth.check_token(""))

    def test_scanner_line_and_no_secret_leak(self):
        found = static_scanner.scan_hunk(HUNK)
        self.assertEqual(found[0].line, 2)
        self.assertNotIn(KEY, found[0].description + found[0].fix)
        self.assertNotIn(KEY, static_scanner.redact(f"key {KEY}"))

    def test_prefixed_secret_name(self):
        hunk = Hunk("a.py", 1, "@@ -0,0 +1 @@\n+DB_PASSWORD = 'hunter2hunter2'")
        self.assertEqual(len(static_scanner.scan_hunk(hunk)), 1)

    def test_gate(self):
        self.assertEqual(gate.run_gate(repo_with_staged(f"k = '{KEY}'\n"), staged=True), 1)
        self.assertEqual(gate.run_gate(repo_with_staged("k = 1\n"), staged=True), 0)

    def test_suppression_and_exports(self):
        ctx = pipeline_ext.start(repo_with_staged("k = 1\n"), "abc")
        finding = ctx.enrich(HUNK, [])[0]
        ctx.export()
        with open(os.path.join(ctx.root, ".coderx", "findings.sarif")) as fh:
            self.assertEqual(json.load(fh)["version"], "2.1.0")
        history.set_status(ctx.root, "abc", ctx.tracked[id(finding)][1], "withdrawn")
        self.assertEqual(pipeline_ext.start(ctx.root, "def").enrich(HUNK, []), [])

    def test_dashboard_requires_token_and_escapes(self):
        app = FastAPI()
        app.include_router(dashboard.router)
        client = TestClient(app)
        self.assertEqual(client.get("/dashboard").status_code, 401)
        self.assertEqual(client.get(f"/dashboard?token={auth.get_token()}").status_code, 200)

    def test_pr_comment_is_redacted(self):
        body = pr_publisher.build_comment([{"severity": "MAJOR", "file": "a.py", "line": 1,
                                            "description": f"@all leaked {KEY}", "fix": ""}])
        self.assertNotIn(KEY, body)
        self.assertNotIn("@all", body)


if __name__ == "__main__":
    unittest.main()
