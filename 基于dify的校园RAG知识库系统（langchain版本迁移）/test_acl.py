"""B2: Verify ACL (role + department_id) and lifecycle/effective_date isolation end-to-end
against BOTH the gateway /v1/hybrid AND the live Dify Chatflow.
"""
import json, os, sys, requests
sys.path.insert(0, r"C:\Users\98429\.gemini\antigravity\brain\96c2f092-e100-4267-b889-15052768ca54\scratch")
from dify import login, S, BASE

login()
STATE = json.load(open(r"C:\Users\98429\.gemini\antigravity\brain\96c2f092-e100-4267-b889-15052768ca54\scratch\dify_state.json"))
APP = STATE["app_id"]
GW = os.environ["GATEWAY_URL"]
KEY = os.environ["GATEWAY_KEY"]

def gw_hybrid(kb, query, role="admin", department_id=None, now=None):
    r = requests.post(
        GW + "/hybrid",
        headers={"Authorization": "Bearer " + KEY},
        json={"kb": kb, "query": query, "post": True, "role": role, "department_id": department_id, "now": now},
        timeout=120,
    )
    r.raise_for_status()
    return r.json()

def dify_ask(kb, query, role="admin", department_id="", now=""):
    r = S.post(
        f"{BASE}/console/api/apps/{APP}/advanced-chat/workflows/draft/run",
        stream=True,
        timeout=180,
        json={
            "inputs": {"kb": kb, "role": role, "department_id": str(department_id), "now": now},
            "query": query,
            "response_mode": "streaming",
            "conversation_id": "",
        },
    )
    ans, doc_ids = "", []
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
        elif ev == "node_finished" and e["data"].get("title") == "拼接上下文与引用":
            cites = json.loads((e["data"].get("outputs") or {}).get("citations") or "[]")
            doc_ids = [c.get("document_id") for c in cites]
        elif ev == "node_finished" and e["data"].get("status") == "failed":
            raise RuntimeError(f"Node failed: {e['data'].get('title')} -> {e['data'].get('error')}")
    return ans.strip(), doc_ids

# --- 1. Gateway /v1/hybrid ACL & effective_date matrix ---
# In KB4: docs 5 & 6 have visibility='departments', department_scope=',1,2,8,9,', effective_date='2026-11-14'
# Docs 12-16 have visibility='public', effective_date='2026-12-06'
q_dept = "按照自然科学类科研业绩计分办法，一级期刊论文计多少分？"  # doc 5 (departments: 1,2,8,9)
q_pub = "留学宿院奖学金的评定标准是什么？"                          # doc 16 (public, effective 2026-12-06)

cases = [
    ("student->dept_doc (must block 5,6)", gw_hybrid("综合类文件汇编", q_dept, role="student"), lambda d: all(json.loads(x["content"].split("\n",1)[0]).get("document_id") not in (5, 6) for x in d["results"])),
    ("staff(dept=99)->dept_doc (must block 5,6)", gw_hybrid("综合类文件汇编", q_dept, role="staff", department_id=99), lambda d: all(json.loads(x["content"].split("\n",1)[0]).get("document_id") not in (5, 6) for x in d["results"])),
    ("staff(dept=1)->dept_doc (must allow 5/6)", gw_hybrid("综合类文件汇编", q_dept, role="staff", department_id=1), lambda d: any(json.loads(x["content"].split("\n",1)[0]).get("document_id") in (5, 6) for x in d["results"])),
    ("admin->dept_doc (must allow 5/6)", gw_hybrid("综合类文件汇编", q_dept, role="admin"), lambda d: any(json.loads(x["content"].split("\n",1)[0]).get("document_id") in (5, 6) for x in d["results"])),
    ("student->pub_doc (must allow 15/16)", gw_hybrid("综合类文件汇编", q_pub, role="student"), lambda d: any(json.loads(x["content"].split("\n",1)[0]).get("document_id") in (15, 16) for x in d["results"])),
    ("future effective_date (now=2026-12-01 blocks 12-16)", gw_hybrid("综合类文件汇编", q_pub, role="student", now="2026-12-01T00:00:00"), lambda d: len(d["results"]) == 0),
]
ok_all = True
print("=== Gateway /v1/hybrid ACL + Effective Date ===")
for name, res, check in cases:
    passed = check(res)
    ok_all = ok_all and passed
    dids = [json.loads(x["content"].split("\n",1)[0]).get("document_id") for x in res["results"]]
    print(f"  [{'PASS' if passed else 'FAIL'}] {name:52s} scope={res['scope']:22s} doc_ids={dids}")

# --- 2. End-to-end Dify Chatflow ACL checks ---
print("\n=== Dify Chatflow End-to-End ACL ===")
a1, d1 = dify_ask("综合类文件汇编", q_dept, role="student")
p1 = all(x not in (5, 6) for x in d1)
print(f"  [{'PASS' if p1 else 'FAIL'}] Dify student->dept_doc  doc_ids={d1} ans={a1[:90].replace(chr(10),' ')}")

a2, d2 = dify_ask("综合类文件汇编", q_dept, role="staff", department_id=1)
p2 = any(x in (5, 6) for x in d2)
print(f"  [{'PASS' if p2 else 'FAIL'}] Dify staff(1)->dept_doc doc_ids={d2} ans={a2[:90].replace(chr(10),' ')}")

a3, d3 = dify_ask("综合类文件汇编", q_pub, role="student", now="2026-12-01T00:00:00")
p3 = len(d3) == 0 and a3.startswith("根据现有知识库无法确定")
print(f"  [{'PASS' if p3 else 'FAIL'}] Dify future-date refuse doc_ids={d3} ans={a3[:90].replace(chr(10),' ')}")

assert ok_all and p1 and p2 and p3, "ACL verification failed!"
print("\nALL B2 ACL & LIFECYCLE CHECKS PASSED")
