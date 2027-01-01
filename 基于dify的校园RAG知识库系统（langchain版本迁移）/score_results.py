"""Score an existing results_*.jsonl with the same judge used by eval_dify_100.py (for apples-to-apples baselines).
    GATEWAY_URL=.../v1 GATEWAY_KEY=.. python score_results.py results_orig_20261231.jsonl orig_20261231
"""
import json, sys, pathlib, concurrent.futures as cf
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import os
os.environ.setdefault("DIFY_STATE", "unused")
from eval_dify_100 import judge, TEST_DIR  # noqa: E402
import re

src, tag = sys.argv[1], sys.argv[2]
items = {}
for n in ("qa_kb3.jsonl", "qa_kb4.jsonl"):
    for l in (TEST_DIR / n).read_text(encoding="utf-8").splitlines():
        if l.strip():
            d = json.loads(l); items[d["id"]] = d
recs = [json.loads(l) for l in (TEST_DIR / src).read_text(encoding="utf-8").splitlines() if l.strip()]
strip = lambda a: re.sub(r"<think>.*?</think>", "", a or "", flags=re.S).strip()
with cf.ThreadPoolExecutor(3) as ex:
    res = list(ex.map(lambda r: judge(items[r["id"]], strip(r.get("answer"))), recs))
scored = [{"id": r["id"], "category": r["category"], "score": s, "reason": w} for r, (s, w) in zip(recs, res)]
(TEST_DIR / f"scores_{tag}.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in scored) + "\n", encoding="utf-8")
by = {}
for x in scored: by.setdefault(x["category"], []).append(x["score"])
tot = sum(x["score"] for x in scored)
secs = [r.get("total_s") for r in recs if r.get("total_s") is not None]
summ = {"n": len(scored), "accuracy": round(tot / len(scored), 4), "correct": sum(x["score"] == 1 for x in scored),
        "partial": sum(x["score"] == 0.5 for x in scored), "wrong": sum(x["score"] == 0 for x in scored),
        "avg_seconds": round(sum(secs) / len(secs), 2) if secs else None,
        "by_category": {c: {"n": len(v), "accuracy": round(sum(v) / len(v), 4)} for c, v in by.items()}}
(TEST_DIR / f"scores_{tag}_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(summ, ensure_ascii=False, indent=2))
