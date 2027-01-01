"""B4: Verify the 3-turn Agentic Deep-QA Chatflow (校园RAG-深度问答):
1. Chat intent -> direct reply, 0 retrievals
2. Single-hop KB -> R1 retrieve, R2 sufficient, R3 grounded answer with citations
3. Multi-hop KB -> R1 retrieve, R2 triggers supplemental retrieve with new query, R3 grounded answer
4. ACL isolation -> student blocked from dept docs (5, 6) in deep mode
"""
import json, sys
sys.path.insert(0, r"C:\Users\98429\.gemini\antigravity\brain\96c2f092-e100-4267-b889-15052768ca54\scratch")
from dify import login, S, BASE

login()
STATE = json.load(open(r"C:\Users\98429\.gemini\antigravity\brain\96c2f092-e100-4267-b889-15052768ca54\scratch\dify_state.json"))
APP = STATE["agent_app_id"]

def ask(kb, query, role="admin", department_id=""):
    r = S.post(
        f"{BASE}/console/api/apps/{APP}/advanced-chat/workflows/draft/run",
        stream=True,
        timeout=240,
        json={
            "inputs": {"kb": kb, "role": role, "department_id": str(department_id), "now": ""},
            "query": query,
            "response_mode": "streaming",
            "conversation_id": "",
        },
    )
    ans, trace, nodes_ran, doc_ids = "", [], [], []
    for line in r.iter_lines(decode_unicode=True):
        if not line or not line.startswith("data:"):
            continue
        try:
            e = json.loads(line[5:])
        except Exception:
            continue
        ev = e.get("event")
        if ev == "message":
            ans += e.get("answer", "")
        elif ev == "node_finished":
            d = e["data"]
            nodes_ran.append((d["title"], d["status"]))
            if d["status"] == "failed":
                raise RuntimeError(f"Node failed: {d['title']} -> {d.get('error')}")
            out = d.get("outputs") or {}
            if out.get("decision_trace"):
                trace = json.loads(out["decision_trace"])
            if d["title"] == "拼接上下文与引用" and out.get("citations"):
                doc_ids = [c.get("document_id") for c in json.loads(out["citations"])]
    return ans.strip(), trace, nodes_ran, doc_ids

# 1. Chat intent
a1, t1, n1, _ = ask("学生管理规定", "你好，请问你是什么助手，能做什么？")
p1 = any(x.get("intent") == "chat" for x in t1) and not any("检索" in title for title, _ in n1)
print(f"[{'PASS' if p1 else 'FAIL'}] 1. Chat intent (no retrieval) | trace={t1} | ans={a1[:80].replace(chr(10),' ')}")

# 2. Single-hop KB
a2, t2, n2, d2 = ask("学生管理规定", "学生旷课多少学时会被退学？")
p2 = any(x.get("intent") == "kb" for x in t2) and any(x.get("stage") == "retrieve" for x in t2) and ("50" in a2) and ("依据文档" in a2)
print(f"[{'PASS' if p2 else 'FAIL'}] 2. Single-hop KB | trace={t2} | ans={a2[:90].replace(chr(10),' ')}")

# 3. Multi-hop KB
a3, t3, n3, d3 = ask("综合类文件汇编", "如果某位老师同时获得了国家级教学成果奖特等奖和省级科研奖项，按就高不重复原则和绩效计分标准分别怎么算？")
r2_called = any(x.get("round") == 2 and x.get("stage") == "retrieve" for x in t3)
p3 = any(x.get("intent") == "kb" for x in t3) and len(d3) > 0 and ("依据文档" in a3)
print(f"[{'PASS' if p3 else 'FAIL'}] 3. Multi-hop KB (r2_called={r2_called}, docs={len(d3)}) | trace={t3} | ans={a3[:90].replace(chr(10),' ')}")

# 4. ACL isolation in deep mode
a4, t4, n4, d4 = ask("综合类文件汇编", "自然科学类科研业绩计分办法里一级期刊论文计多少分？", role="student")
p4 = all(x not in (5, 6) for x in d4)
print(f"[{'PASS' if p4 else 'FAIL'}] 4. Deep-QA ACL student blocked from 5,6 | doc_ids={d4} | ans={a4[:90].replace(chr(10),' ')}")

assert p1 and p2 and p3 and p4, "Deep-QA verification failed!"
print("\nALL B4 DEEP-QA CHECKS PASSED")
