import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(sys.path[0], "eval"))

import autofix  # noqa: E402
import code_context  # noqa: E402
import harvest  # noqa: E402
from diff_extractor import Hunk  # noqa: E402
from prompt_builder import build_prompt  # noqa: E402


def make_repo(files):
    root = tempfile.mkdtemp()
    subprocess.run(["git", "init", "-q", root], check=True)
    commit(root, files, "init")
    return root


def commit(root, files, message):
    for name, text in files.items():
        Path(root, name).write_text(text)
    subprocess.run(["git", "-C", root, "add", "."], check=True)
    subprocess.run(["git", "-C", root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", message],
                   check=True)


BUGGY = "def run(x):\n    return eval(x)\n"
FINDING = {"file": "a.py", "line": 2, "description": "eval on input", "fix": "parse safely"}
GOOD = "<<<FIX\ndef run(x):\n    return int(x)\nFIX>>>"


class FeatureTests(unittest.TestCase):
    def test_context_lists_callers_from_other_files(self):
        root = make_repo({"a.py": BUGGY, "b.py": "from a import run\nrun(input())\n"})
        hunk = Hunk("a.py", 1, "@@ -1,2 +1,2 @@\n def run(x):\n+    return eval(x)")
        code_context.attach(root, [hunk])
        self.assertIn("b.py:2: run(input())", hunk.context)
        self.assertIn("b.py:2", build_prompt(hunk))

    def test_fix_is_verified_and_original_untouched(self):
        root = make_repo({"a.py": BUGGY})
        new, diff = autofix.propose(root, FINDING, lambda _: GOOD)
        self.assertIn("+    return int(x)", diff)
        check = f'"{sys.executable}" -c "import a; assert a.run(\'2\') == 2"'
        self.assertTrue(autofix.run_tests(root, "a.py", new, check))
        self.assertEqual(Path(root, "a.py").read_text(), BUGGY)

    def test_bad_fixes_are_rejected(self):
        root = make_repo({"a.py": BUGGY})
        for reply in ("no markers", "<<<FIX\ndef run(x:\nFIX>>>",
                      "<<<FIX\ndef run(x):\n    eval(x)\n    return eval(x)\nFIX>>>"):
            with self.assertRaises((ValueError, SyntaxError)):
                autofix.propose(root, FINDING, lambda _: reply)
        with self.assertRaises(ValueError):
            autofix.propose(root, {**FINDING, "file": "../x.py"}, lambda _: GOOD)

    def test_harvest_finds_code_before_the_fix(self):
        root = make_repo({"a.py": BUGGY})
        commit(root, {"a.py": "def run(x):\n    return int(x)\n"}, "fix eval bug")
        cases = harvest.harvest(root)
        self.assertIn("eval(x)", cases[0]["code"])
        self.assertIsNone(cases[0]["bug"])


if __name__ == "__main__":
    unittest.main()
