"""Collects candidate bug cases from fix commits. A human must set "bug" to true/false."""
import argparse
import json
import re
import subprocess


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=True).stdout


def harvest(repo: str, limit: int = 100) -> list:
    cases = []
    for sha in git(repo, "log", f"-{limit}", "-i", "-E", "--grep=fix|bug|vuln|security", "--format=%H").split():
        diff = git(repo, "show", sha, "--format=", "--unified=0")
        name, removed = None, []
        for line in diff.splitlines() + ["diff --git end"]:
            if line.startswith(("diff --git", "@@")):
                if name and removed:  # removed lines are the code as it was before the fix
                    cases.append({"name": f"{sha[:7]}-{len(cases)}", "file": name,
                                  "code": "\n".join(removed), "bug": None, "keywords": []})
                removed = []
            elif line.startswith("--- a/"):
                name = line[6:]
            elif line.startswith("-") and not line.startswith("---"):
                removed.append(line[1:])
    return [c for c in cases if re.search(r"\.(py|js|ts|java|c|cpp|go)$", c["file"])]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo")
    parser.add_argument("--out", default="candidates.jsonl")
    args = parser.parse_args()
    found = harvest(args.repo)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.writelines(json.dumps(c) + "\n" for c in found)
    print(f"{len(found)} candidates written to {args.out}. Label each one before use.")
