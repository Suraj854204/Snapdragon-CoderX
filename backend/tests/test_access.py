import asyncio
import json
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("CODERX_HOME", tempfile.mkdtemp())

import access  # noqa: E402
import review_session  # noqa: E402
import ws_broadcaster as wsb  # noqa: E402
from response_parser import Finding  # noqa: E402


class FakeSocket:
    def __init__(self):
        self.sent = []

    async def send(self, message):
        self.sent.append(json.loads(message))


def finding():
    return Finding("MAJOR", "a.py", 1, "d")


class AccessTests(unittest.TestCase):
    def test_roles_and_revocation(self):
        token = access.add_device("phone-a", "reviewer")
        self.assertEqual(access.identify(token), ("phone-a", "reviewer"))
        access.revoke("phone-a")
        self.assertIsNone(access.identify(token))

    def test_viewer_cannot_decide(self):
        registry = review_session.session
        registry.start_new_session()
        finding_id = registry.add(finding(), "x")
        socket = FakeSocket()
        wsb._client_tokens[socket] = access.add_device("viewer-1", "viewer")
        message = json.dumps({"type": "finding_decision", "finding_id": finding_id, "decision": "approved"})
        asyncio.run(wsb._handle_incoming_message(message, socket))
        self.assertEqual(socket.sent[0]["type"], "decision_error")
        self.assertIsNone(registry.get_decision(finding_id))

    def test_old_review_survives_a_new_one(self):
        registry = review_session.SessionRegistry()
        registry.start_new_session()
        first = registry.add(finding(), "x")
        thread = threading.Thread(target=lambda: (registry.start_new_session(), registry.add(finding(), "y")))
        thread.start()
        thread.join()
        self.assertIsNone(registry.record_decision(first, "approved"))
        self.assertEqual(registry.get_decision(first).decision, "approved")


if __name__ == "__main__":
    unittest.main()
