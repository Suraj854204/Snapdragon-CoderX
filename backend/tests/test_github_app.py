import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("CODERX_HOME", tempfile.mkdtemp())

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402

import github_app  # noqa: E402
import pipeline_ext  # noqa: E402
from response_parser import Finding  # noqa: E402
from review_session import FindingDecision, ReviewedFinding  # noqa: E402

SHA = "a" * 40
PAYLOAD = {"action": "opened", "installation": {"id": 5}, "repository": {"full_name": "o/r"},
           "pull_request": {"number": 2, "head": {"sha": SHA}}}


def finding(path="static-rule"):
    return Finding("CRITICAL", "a.py", 3, "key committed", inference_path=path)


class GitHubAppTests(unittest.TestCase):
    def setUp(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        fh = tempfile.NamedTemporaryFile(delete=False)
        fh.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                   serialization.NoEncryption()))
        fh.close()
        self.env = mock.patch.dict(os.environ, {"CODERX_GITHUB_APP_ID": "1",
                                                "CODERX_GITHUB_PRIVATE_KEY_PATH": fh.name})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.calls = []

        def fake(method, url, **kwargs):
            self.calls.append((method, url, kwargs.get("json")))
            reply = mock.Mock(text="diff")
            reply.json.return_value = {"token": "t"}
            return reply

        patcher = mock.patch("requests.request", fake)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_bad_events_are_ignored(self):
        self.assertIsNone(github_app.parse_event({**PAYLOAD, "action": "closed"}))
        self.assertIsNone(github_app.parse_event({**PAYLOAD, "repository": {"full_name": "../x"}}))
        self.assertIsNotNone(github_app.parse_event(PAYLOAD))

    def test_only_rules_block(self):
        self.assertEqual(github_app.check_result([finding()])["conclusion"], "failure")
        self.assertEqual(github_app.check_result([finding("npu:qnn")])["conclusion"], "neutral")
        self.assertEqual(github_app.check_result([])["conclusion"], "success")

    def test_check_run_then_comments_after_approval(self):
        item = finding()
        with mock.patch.object(pipeline_ext, "findings_for", return_value=[item]):
            github_app.review_pr(github_app.parse_event(PAYLOAD), lambda diff: {"commit": "PR-x"})
        self.assertTrue(self.calls[-1][1].endswith("/check-runs"))
        self.assertFalse(any(url.endswith("/reviews") for _, url, _ in self.calls))
        decision = FindingDecision(ReviewedFinding(item, "diff"), "approved")
        github_app.post_approved("PR-x", [decision])
        self.assertEqual(self.calls[-1][2]["comments"][0]["line"], 3)


if __name__ == "__main__":
    unittest.main()
