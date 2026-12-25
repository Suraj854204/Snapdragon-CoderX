"""Measures detection (recall) and false alarms (precision) on labelled cases.

  python eval/run_eval.py          # static scanner only
  python eval/run_eval.py --llm    # scanner + your configured model (Ollama or NPU)
"""
import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))

import static_scanner  # noqa: E402
from diff_extractor import Hunk  # noqa: E402


def flagged(case: dict, use_llm: bool) -> bool:
    lines = case["code"].splitlines()
    hunk = Hunk(case["file"], 1, "\n".join([f"@@ -0,0 +1,{len(lines)} @@"] + ["+" + line for line in lines]))
    if static_scanner.scan_hunk(hunk):
        return True
    if not use_llm:
        return False
    import llm_client
    from prompt_builder import build_prompt
    from response_parser import parse_findings
    found = parse_findings(llm_client.review_hunk(build_prompt(hunk)).raw_output)
    serious = [f for f in found if f.severity in ("CRITICAL", "MAJOR")]
    if not case["bug"]:
        return bool(serious)
    # a bug only counts if the model names the right problem
    return any(k in f.description.lower() for f in serious for k in case["keywords"])


def score(results: list) -> dict:
    tp = sum(1 for bug, hit in results if bug and hit)
    fn = sum(1 for bug, hit in results if bug and not hit)
    fp = sum(1 for bug, hit in results if not bug and hit)
    return {"caught": tp, "bugs": tp + fn, "false_alarms": fp,
            "recall": tp / (tp + fn) if tp + fn else 0.0,
            "precision": tp / (tp + fp) if tp + fp else 0.0}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llm", action="store_true")
    parser.add_argument("--cases", default=str(HERE / "cases.jsonl"))
    parser.add_argument("--save-baseline", action="store_true")
    parser.add_argument("--check", action="store_true", help="fail if worse than baseline")
    args = parser.parse_args()
    if args.llm:
        import llm_client
        if llm_client.MOCK_MODE:
            raise SystemExit("Unset CODERX_MOCK_LLM: mock answers would give meaningless scores.")
    cases = [json.loads(line) for line in Path(args.cases).read_text(encoding="utf-8").splitlines()]
    cases = [c for c in cases if c["bug"] is not None]  # skip unlabelled
    start, results = time.time(), []
    for case in cases:
        hit = flagged(case, args.llm)
        results.append((case["bug"], hit))
        if hit != case["bug"]:
            print(("MISSED      " if case["bug"] else "FALSE ALARM ") + case["name"])
    s = score(results)
    print(f"\n{'scanner + LLM' if args.llm else 'scanner only'}: caught {s['caught']}/{s['bugs']} "
          f"(recall {s['recall']:.0%}), false alarms {s['false_alarms']}/{len(cases) - s['bugs']}, "
          f"precision {s['precision']:.0%}, {time.time() - start:.1f}s")

    baseline = HERE / ("baseline_llm.json" if args.llm else "baseline.json")
    if args.save_baseline:
        baseline.write_text(json.dumps({"recall": s["recall"], "precision": s["precision"]}))
    if args.check:
        old = json.loads(baseline.read_text())
        worse = [k for k in old if s[k] < old[k] - 1e-9]
        if worse:
            raise SystemExit(f"Accuracy regression in: {', '.join(worse)}")


if __name__ == "__main__":
    main()
