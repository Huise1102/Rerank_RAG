"""Run the 100-question campus QA set against the Dify chatflow, then auto-score with the
same judge prompt/model as 云端服务器部署测试/scripts/score_100.py (Qwen3-30B via the AutoDL gateway).

    DIFY_EMAIL=.. DIFY_PW=.. GATEWAY_URL=.../v1 GATEWAY_KEY=.. python eval_dify_100.py [--limit N] [--workers 2]
Outputs (next to the question sets): results_dify_100.jsonl, scores_dify_100.jsonl, scores_dify_100_summary.json
"""
import argparse, json, os, re, sys, time, base64, pathlib, concurrent.futures as cf
import requests

HERE = pathlib.Path(__file__).resolve().parent
TEST_DIR = HERE.parent / "基于LangChain的校园RAG知识库系统" / "测试语料" / "问答测试_20261123"
KB_NAME = {3: "学生管理规定", 4: "综合类文件汇编"}
BASE = os.environ.get("DIFY_BASE", "http://localhost:8080")
STATE = pathlib.Path(os.environ["DIFY_STATE"])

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


def login():
    s = requests.Session(); s.trust_env = False
    pw = base64.b64encode(os.environ["DIFY_PW"].encode()).decode()
    r = s.post(f"{BASE}/console/api/login", json={"email": os.environ["DIFY_EMAIL"], "password": pw, "remember_me": True}, timeout=30)
    r.raise_for_status()
    tok = (r.json().get("data") or {}).get("access_token")
    if tok: s.headers["Authorization"] = "Bearer " + tok
    if s.cookies.get("csrf_token"): s.headers["X-CSRF-Token"] = s.cookies.get("csrf_token")
    return s


def ask(sess, app_id, item):
    t0 = time.time()
    rec = {"id": item["id"], "kb_id": item["kb_id"], "category": item["category"], "question": item["question"], "model": "dify-qwen3-30b-a3b"}
    try:
        r = sess.post(f"{BASE}/console/api/apps/{app_id}/advanced-chat/workflows/draft/run", stream=True, timeout=300,
                      json={"inputs": {"kb": KB_NAME[item["kb_id"]]}, "query": item["question"], "response_mode": "streaming", "conversation_id": ""})
        ans, hits, err = "", 0, None
        for line in r.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data:"): continue
            try: e = json.loads(line[5:])
            except Exception: continue
            ev = e.get("event")
            if ev == "message": ans += e.get("answer", "")
            elif ev == "node_finished" and e["data"].get("title", "").startswith("检索·"):
                hits = len((e["data"].get("outputs") or {}).get("result") or [])
            elif ev == "node_finished" and e["data"].get("status") == "failed": err = e["data"].get("error")
            elif ev == "error": err = e.get("message") or json.dumps(e, ensure_ascii=False)[:200]
        rec.update(answer=ans.strip(), citations=hits, error=err)
    except Exception as exc:  # noqa: BLE001
        rec.update(answer="", citations=0, error=str(exc)[:200])
    rec["total_s"] = round(time.time() - t0, 2)
    return rec


def judge(item, answer):
    import requests as rq
    if not (answer or "").strip():
        return 0.0, "空回答（生成失败）"   # 防止判分模型对空回答臆测给分
    prompt = PROMPT.format(question=item["question"], reference=item["reference_answer"], answer=(answer or "")[:4000]) + "\n/no_think"
    r = rq.post(os.environ["GATEWAY_URL"] + "/chat/completions", headers={"Authorization": "Bearer " + os.environ["GATEWAY_KEY"]},
                json={"model": "qwen3-30b-a3b", "messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": 200}, timeout=120)
    text = re.sub(r"</?think>", "", (r.json()["choices"][0]["message"]["content"] or "")).strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m: return 0.0, "判分输出无法解析"
    try:
        d = json.loads(m.group(0)); sc = float(d.get("score", 0))
        return (1.0 if sc >= 0.75 else 0.5 if sc >= 0.25 else 0.0), str(d.get("reason", ""))[:80]
    except Exception as exc:  # noqa: BLE001
        return 0.0, f"判分解析异常：{exc}"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--limit", type=int); ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--tag", default="dify_100"); a = ap.parse_args()
    items = []
    for n in ("qa_kb3.jsonl", "qa_kb4.jsonl"):
        items += [json.loads(l) for l in (TEST_DIR / n).read_text(encoding="utf-8").splitlines() if l.strip()]
    if a.limit: items = items[: a.limit]
    app_id = json.loads(STATE.read_text(encoding="utf-8"))["app_id"]
    sess = login()
    out = TEST_DIR / f"results_{a.tag}.jsonl"
    recs = {}
    with cf.ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(ask, sess, app_id, it): it for it in items}
        for i, f in enumerate(cf.as_completed(futs), 1):
            r = f.result(); recs[r["id"]] = r
            print(f"[{i}/{len(items)}] {r['id']} {r['total_s']}s hits={r['citations']} err={r['error']}", flush=True)
    ordered = [recs[it["id"]] for it in items]
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in ordered) + "\n", encoding="utf-8")
    scored = []
    with cf.ThreadPoolExecutor(a.workers) as ex:
        res = list(ex.map(lambda it: judge(it, recs[it["id"]]["answer"]), items))
    for it, (sc, why) in zip(items, res):
        scored.append({"id": it["id"], "category": it["category"], "score": sc, "reason": why})
    (TEST_DIR / f"scores_{a.tag}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in scored) + "\n", encoding="utf-8")
    by = {}
    for r in scored: by.setdefault(r["category"], []).append(r["score"])
    tot = sum(r["score"] for r in scored)
    summ = {"n": len(scored), "accuracy": round(tot / len(scored), 4), "correct": sum(r["score"] == 1.0 for r in scored),
            "partial": sum(r["score"] == 0.5 for r in scored), "wrong": sum(r["score"] == 0.0 for r in scored),
            "avg_seconds": round(sum(r["total_s"] for r in ordered) / len(ordered), 2),
            "errors": sum(1 for r in ordered if r["error"]),
            "by_category": {c: {"n": len(v), "accuracy": round(sum(v) / len(v), 4)} for c, v in by.items()}}
    (TEST_DIR / f"scores_{a.tag}_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
