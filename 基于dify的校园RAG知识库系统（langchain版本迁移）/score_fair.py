"""Fair apples-to-apples scorer for all 100-question result files.
Fixes two bugs in earlier automated scoring:
1. Empty answers immediately score 0.0 (never sent to judge).
2. Explicitly instructs judge that "XX学院" in anonymized reference_answer == "宿迁学院" in live docs,
   and 《学生手册》 is the compilation title of the student regulations, so judge scores on
   substantive correctness (conclusions, conditions, numbers, procedures) rather than anonymization mismatch.

Usage:
    GATEWAY_URL=.../v1 GATEWAY_KEY=... python score_fair.py <results_path> <tag>
"""
import concurrent.futures as cf
import json
import os
import pathlib
import re
import sys
import requests

HERE = pathlib.Path(__file__).resolve().parent
TEST_DIR = HERE.parent / "基于LangChain的校园RAG知识库系统" / "测试语料" / "问答测试_20261123"

FAIR_PROMPT = """你是校园知识库问答的评分员。请根据【参考答案】判断【模型回答】的实质内容是否正确。

评分标准：
- 1.0：核心结论正确，关键条件/数字/流程基本齐全
- 0.5：方向正确，但漏掉关键条件、数字或步骤
- 0.0：结论错误、答非所问、编造与制度相反的事实，或拒答

重要说明（避免误判）：
1. 【参考答案】中的“XX学院”是脱敏占位符，对应【模型回答】中的“宿迁学院”，两者完全等价，不得因此判错或扣分。
2. 《学生手册》是学生管理类规章的汇编文件名，模型引用《学生手册》或其中具体制度名称均属正常，不得因书名/文号写法与参考答案不同而扣分。
3. 只要核心结论、关键数字、条件与参考答案一致，模型补充了原文中的合理细节（如流程、条款号）不扣分。

只输出一个 JSON 对象，不要输出其他内容：
{{"score": 0.0, "reason": "不超过40字的原因"}}

【问题】
{question}

【参考答案】
{reference}

【模型回答】
{answer}
"""


def strip_think(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S | re.I).strip()


def judge_one(item: dict, answer: str) -> tuple[float, str]:
    clean = strip_think(answer)
    if not clean:
        return 0.0, "空回答（生成失败）"
    if clean.startswith("根据现有知识库无法确定"):
        return 0.0, "模型拒答"
    prompt = FAIR_PROMPT.format(
        question=item["question"],
        reference=item["reference_answer"],
        answer=clean[:4000],
    ) + "\n/no_think"
    r = requests.post(
        os.environ["GATEWAY_URL"] + "/chat/completions",
        headers={"Authorization": "Bearer " + os.environ["GATEWAY_KEY"]},
        json={
            "model": "qwen3-30b-a3b",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "max_tokens": 200,
        },
        timeout=120,
    )
    r.raise_for_status()
    text = strip_think(r.json()["choices"][0]["message"]["content"] or "")
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return 0.0, "判分输出无法解析"
    try:
        d = json.loads(m.group(0))
        sc = float(d.get("score", 0))
        return (1.0 if sc >= 0.75 else 0.5 if sc >= 0.25 else 0.0), str(d.get("reason", ""))[:80]
    except Exception as exc:  # noqa: BLE001
        return 0.0, f"判分解析异常：{exc}"


def main():
    src = pathlib.Path(sys.argv[1])
    if not src.is_absolute():
        src = TEST_DIR / src
    tag = sys.argv[2]
    items = {}
    for n in ("qa_kb3.jsonl", "qa_kb4.jsonl"):
        for line in (TEST_DIR / n).read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                items[d["id"]] = d
    recs = [json.loads(line) for line in src.read_text(encoding="utf-8").splitlines() if line.strip()]
    with cf.ThreadPoolExecutor(3) as ex:
        res = list(ex.map(lambda r: judge_one(items[r["id"]], r.get("answer", "")), recs))
    scored = [{"id": r["id"], "kb_id": r.get("kb_id"), "category": r["category"], "score": s, "reason": w}
              for r, (s, w) in zip(recs, res)]
    (TEST_DIR / f"scores_{tag}.jsonl").write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in scored) + "\n", encoding="utf-8"
    )
    by_cat, by_kb = {}, {}
    for x in scored:
        by_cat.setdefault(x["category"], []).append(x["score"])
        by_kb.setdefault(str(x.get("kb_id") or x["id"][:3]), []).append(x["score"])
    tot = sum(x["score"] for x in scored)
    secs = [r.get("total_s") for r in recs if r.get("total_s") is not None]
    summ = {
        "tag": tag,
        "n": len(scored),
        "accuracy": round(tot / len(scored), 4),
        "correct": sum(x["score"] == 1.0 for x in scored),
        "partial": sum(x["score"] == 0.5 for x in scored),
        "wrong": sum(x["score"] == 0.0 for x in scored),
        "avg_seconds": round(sum(secs) / len(secs), 2) if secs else None,
        "by_kb": {k: round(sum(v) / len(v), 4) for k, v in by_kb.items()},
        "by_category": {c: {"n": len(v), "accuracy": round(sum(v) / len(v), 4)} for c, v in by_cat.items()},
    }
    (TEST_DIR / f"scores_{tag}_summary.json").write_text(
        json.dumps(summ, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summ, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
