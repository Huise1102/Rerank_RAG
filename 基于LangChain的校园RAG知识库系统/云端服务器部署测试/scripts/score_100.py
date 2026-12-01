#!/usr/bin/env python3
"""对 100 题结果自动判分：1.0 / 0.5 / 0.0。

参考答案从同一目录下的 qa_kb3.jsonl、qa_kb4.jsonl 读取，
默认处理 测试语料/问答测试_20261123/results_qwen3_30b_100.jsonl。
可通过环境变量覆盖：
  OPENAI_BASE_URL  OPENAI_API_KEY  JUDGE_MODEL  TEST_DIR
"""
from __future__ import annotations

import json
import os
import re
from collections import defaultdict
from pathlib import Path

from openai import OpenAI

BASE = Path(os.environ.get(
    "TEST_DIR",
    Path(__file__).resolve().parents[2] / "测试语料" / "问答测试_20261123",
))
RESULTS = BASE / "results_qwen3_30b_100.jsonl"
SCORES = BASE / "scores_qwen3_30b_100.jsonl"
SUMMARY = BASE / "scores_qwen3_30b_100_summary.json"

MODEL = os.environ.get("JUDGE_MODEL", "qwen3-30b-a3b")
client = OpenAI(
    base_url=os.environ.get("OPENAI_BASE_URL", "http://127.0.0.1:8000/v1"),
    api_key=os.environ.get("OPENAI_API_KEY", "EMPTY"),
)

PROMPT = """你是校园知识库问答的评分员。请根据【参考答案】判断【模型回答】是否正确。

评分标准：
- 1.0：核心结论正确，关键条件/数字/流程基本齐全
- 0.5：方向正确，但漏掉关键条件、数字或步骤
- 0.0：结论错误、答非所问、编造事实或拒答

只输出一个 JSON 对象，不要输出其他内容：
{{"score": 0.0, "reason": "不超过40字的原因"}}

【问题】
{question}

【参考答案】
{reference}

【模型回答】
{answer}
"""


def load_questions() -> dict[str, dict]:
    """读取题库，取 reference_answer 作为判分依据。"""
    items: dict[str, dict] = {}
    for name in ("qa_kb3.jsonl", "qa_kb4.jsonl"):
        path = BASE / name
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                item = json.loads(line)
                items[item["id"]] = item
    return items


def call_judge(question: str, reference: str, answer: str) -> tuple[float, str]:
    resp = client.chat.completions.create(
        model=MODEL,
        messages=[{
            "role": "user",
            "content": PROMPT.format(
                question=question,
                reference=reference,
                answer=(answer or "")[:4000],
            ),
        }],
        temperature=0,
        max_tokens=200,
    )
    text = (resp.choices[0].message.content or "").strip()
    text = re.sub(r"</?think>", "", text).strip()
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return 0.0, "判分输出无法解析"
    try:
        data = json.loads(match.group(0))
        score = float(data.get("score", 0))
        score = 1.0 if score >= 0.75 else 0.5 if score >= 0.25 else 0.0
        return score, str(data.get("reason", ""))[:80]
    except Exception as exc:  # noqa: BLE001
        return 0.0, f"判分解析异常：{exc}"


def main() -> None:
    questions = load_questions()
    rows = [json.loads(line) for line in RESULTS.read_text(encoding="utf-8").splitlines() if line.strip()]
    scored = []
    for idx, row in enumerate(rows, 1):
        qid = row.get("id", "")
        reference = questions.get(qid, {}).get("reference_answer") or row.get("reference", "")
        score, reason = call_judge(row.get("question", ""), reference, row.get("answer", ""))
        scored.append({
            "id": qid,
            "category": row.get("category", ""),
            "score": score,
            "reason": reason,
        })
        print(f"[{idx}/{len(rows)}] {qid} -> {score} {reason}", flush=True)

    SCORES.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in scored) + "\n",
        encoding="utf-8",
    )

    by_cat: dict[str, list[float]] = defaultdict(list)
    for row in scored:
        by_cat[row["category"] or "unknown"].append(row["score"])

    total = sum(row["score"] for row in scored)
    summary = {
        "n": len(scored),
        "accuracy": round(total / len(scored), 4) if scored else 0,
        "correct": sum(1 for row in scored if row["score"] == 1.0),
        "partial": sum(1 for row in scored if row["score"] == 0.5),
        "wrong": sum(1 for row in scored if row["score"] == 0.0),
        "by_category": {
            cat: {
                "n": len(values),
                "score": round(sum(values), 1),
                "accuracy": round(sum(values) / len(values), 4),
            }
            for cat, values in by_cat.items()
        },
    }
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
