"""B3: Generate Dify Chatflow DSL replicating the campus RAG 3-turn Agentic Deep-QA pipeline.
Source of truth: backend/src/agent/loop.py and backend/src/agent/prompts.py.

Flow:
  Start (kb, role, department_id, now)
    -> Intent LLM (INTENT_SYSTEM_PROMPT, /no_think) -> Parse Intent
       |-- chat -> Direct Chat LLM -> Chat Post -> Answer (no retrieval)
       |-- kb   -> R1 Plan LLM (rewrite formal query or clarify; KB cannot skip retrieval)
                   |-- clarify -> Answer (clarifying question)
                   |-- retrieve -> R1 Vector Top50 -> R1 Gateway /v1/hybrid (ACL + post=True) -> R1 Merge
                                   -> R2 Evidence Check LLM (sufficient? or rewrite next_query)
                                      |-- need_more -> R2 Vector Top50 -> R2 Gateway /v1/hybrid -> R2 Merge
                                      |-- sufficient -> skip R2
                                   -> Merge Evidence (up to 12 chunks) + Trace
                                   -> Format Context -> Hit?
                                      |-- no  -> Refuse Answer
                                      |-- yes -> R3 Final LLM (Qwen3 thinking ON, max_tokens=8000)
                                                 -> Postprocess (citations + sources block + decision_trace)
                                                 -> Final Answer
"""
import json
import os
import sys
import yaml

STATE = r"C:\Users\98429\.gemini\antigravity\brain\96c2f092-e100-4267-b889-15052768ca54\scratch\dify_state.json"
OUT = sys.argv[1] if len(sys.argv) > 1 else "校园RAG-深度问答.yml"
state = json.load(open(STATE, encoding="utf-8"))
DS3, DS4 = state["dataset_kb3"], state["dataset_kb4"]

LLM_PROVIDER = "langgenius/openai_api_compatible/openai_api_compatible"
LLM_NAME = "qwen3-30b-a3b"
THINK = os.environ.get("QWEN_THINK", "1") == "1"

REFUSAL = "根据现有知识库无法确定，本问题未找到可核验的制度依据。"
DISCLAIMER = "本回答由系统根据知识库自动生成，仅供参考，具体以正式文件为准。"

# ---- verbatim from backend/src/agent/prompts.py
INTENT_SYSTEM_PROMPT = (
    "你是校园知识库问答系统的意图识别器。阅读最近对话和用户最新一句，判断两个字段：\n"
    "主题：assistant（询问助手本身：你是谁、你是什么模型、你有什么功能、你能做什么、怎么使用）"
    "| policy（询问校园制度内容：规定、条件、流程、时间、材料、金额、处分等）"
    "| general（寒暄、致谢、闲聊、情绪表达）\n"
    "检索：yes（回答需要查制度原文）| no（不需要查询）\n"
    "判断要点：\n"
    "1. 出现「你/您」不等于问助手。如「你能告诉我一等奖学金条件吗」「帮我查请假流程」"
    "主题仍是 policy，检索 yes。\n"
    "2. 只有问题主语是助手、且询问身份/能力/功能/用法时，主题才是 assistant，检索 no。\n"
    "3. 承接上一轮制度问答的追问（如「那第二条呢」「为什么」），主题 policy，检索 yes；"
    "承接助手自我介绍或闲聊的追问（如「详细说说」），主题 assistant 或 general，检索 no。\n"
    "只输出两行：主题=... 检索=...，不要解释。"
)

R1_PLAN_PROMPT = (
    "你是校园知识库智能问答的第 1 轮检索规划器。本轮意图已确认为制度问答（KB），必须先检索，禁止凭记忆作答。\n"
    "请你做两件事之一，只输出一个 JSON 对象，不要输出其他内容：\n"
    "1. 绝大多数情况：把用户的口语化问题改写成规范、完整的校园制度检索词（若为追问，结合最近对话补全主题），输出：\n"
    '   {"action": "retrieve", "query": "规范检索词", "reason": "不超过25字"}\n'
    "2. 仅当问题存在严重歧义、缺少决定性前提且无法直接检索时，输出反问：\n"
    '   {"action": "clarify", "question": "简明反问句", "reason": "不超过25字"}\n'
)

R2_CHECK_PROMPT = (
    "你是校园知识库智能问答的第 2 轮证据评估器。阅读用户问题和第 1 轮检索到的资料片段，判断是否已足够完整回答问题：\n"
    "- 若资料已包含回答所需的核心条款、数字、条件或流程（特别是单跳问题），输出：\n"
    '  {"sufficient": true, "next_query": "", "reason": "不超过25字"}\n'
    "- 若是多跳/复合问题、或明显漏掉关键条款/表格/折算标准，需要补充检索，则给出与第 1 轮不同的新检索词，输出：\n"
    '  {"sufficient": false, "next_query": "不同的补充检索词", "reason": "不超过25字"}\n'
    "只输出一个 JSON 对象，不要输出其他内容。"
)

AGENT_FINAL_SYSTEM_PROMPT = (
    "你是校园知识库的智能问答助手，服务对象是学生和教职工。\n"
    "本轮为最终作答轮，只能依据提供的检索证据回答，禁止凭记忆编造条款、数字或办理时限。\n"
    "回答前先通读全部参考资料：表格行、逐条说明、括号补充同样属于有效依据。\n"
    "只有当所有参考资料都与问题无关时，才输出：" + REFUSAL + "\n"
    "若问题点名了书名号内的文件、附件号或表号，以该文件或该表的条款为准；"
    "引用表格数据时先确认表名与问题对象一致，涉及比例、扣减或折算时先写出计算式再给出结果。\n"
    "回答使用简体中文和 Markdown：先用一句话给出结论，再用小标题分区，依据与步骤用有序列表或表格呈现；"
    "引用编号必须与参考资料序号一致，例如 [1]、[2]，方括号只用于证据编号，引用条款写成「第三十八条」而非 [38]。"
    "不要重复问题，不要写客套话。"
)

CHAT_DIRECT_PROMPT = (
    "你是校园知识库智能问答助手，服务对象是学生和教职工。"
    "用户本轮属于寒暄、致谢或询问助手功能，请用简洁友好的简体中文直接自然回复，不要编造具体制度条款。"
)

# ---- Code nodes
CODE_PARSE_INTENT = r'''
import json, re

def main(raw: str) -> dict:
    label = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.S | re.I).strip()
    subj = re.search(r"主题\s*[=:：]\s*(assistant|policy|general|助手|制度|通用)", label, re.I)
    need = re.search(r"检索\s*[=:：]\s*(yes|no|是|否)", label, re.I)
    if not label:
        intent = "kb"
    elif subj:
        intent = "kb" if subj.group(1).lower() in ("policy", "制度") else "chat"
    elif need:
        intent = "kb" if need.group(1).lower() in ("yes", "是") else "chat"
    elif "CHAT" in label.upper() or "闲聊" in label:
        intent = "chat"
    else:
        intent = "kb"
    trace = [{"round": 0, "stage": "intent", "intent": intent, "raw": label[:80]}]
    return {"intent": intent, "trace": json.dumps(trace, ensure_ascii=False)}
'''

CODE_CHAT_POST = r'''
import json, re

def main(text: str, trace: str) -> dict:
    visible = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S | re.I).strip()
    tr = json.loads(trace or "[]")
    tr.append({"round": 1, "stage": "answer", "action": "direct_chat"})
    return {"answer": visible or "你好！我是校园知识库问答助手，请问有什么校园制度问题我可以帮你查询？",
            "decision_trace": json.dumps(tr, ensure_ascii=False)}
'''

CODE_R1_PARSE = r'''
import json, re

def main(raw: str, orig_query: str, trace: str) -> dict:
    clean = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.S | re.I).strip()
    m = re.search(r"\{.*\}", clean, re.S)
    action, query, clarify_q, reason = "retrieve", orig_query, "", "默认检索"
    if m:
        try:
            d = json.loads(m.group(0))
            act = str(d.get("action") or "retrieve").strip().lower()
            reason = str(d.get("reason") or "")[:60]
            if act == "clarify" and str(d.get("question") or "").strip():
                action = "clarify"
                clarify_q = str(d["question"]).strip()
            else:
                # 强制拦截：KB 意图第 1 轮必须检索，不允许直接作答
                action = "retrieve"
                q = str(d.get("query") or "").strip()
                query = q[:200] if q else orig_query
        except Exception:
            pass
    tr = json.loads(trace or "[]")
    tr.append({"round": 1, "stage": "plan", "action": action, "query": query if action == "retrieve" else clarify_q, "reason": reason})
    return {"action": action, "query": query, "clarify_q": clarify_q, "trace": json.dumps(tr, ensure_ascii=False)}
'''

CODE_HY_BODY = r'''
import json

def main(query: str, kb: str, vector: list, role: str, department_id: str, now: str) -> dict:
    texts = [str(item.get("content") or "") for item in (vector or [])]
    dept = int(str(department_id).strip()) if str(department_id or "").strip().isdigit() else None
    payload = {
        "kb": kb, "query": query, "vector": texts, "bm25_k": 50, "rrf_k": 60,
        "keep": 12, "top_n": 5, "post": True,
        "role": (role or "admin").strip() or "admin",
        "department_id": dept,
        "now": (now or "").strip() or None,
    }
    return {"body": json.dumps(payload, ensure_ascii=False)}
'''

CODE_R1_MERGE = r'''
import json

def _cid(c: str) -> str:
    try:
        return str(json.loads((c or "").split("\n", 1)[0]).get("chunk_id") or "")
    except Exception:
        return ""

def main(resp: str, query: str, trace: str) -> dict:
    try:
        res = json.loads(resp or "{}").get("results") or []
    except Exception:
        res = []
    ev, seen, previews = [], set(), []
    for item in res:
        c = item.get("content", "")
        k = _cid(c) or c[:64]
        if k in seen:
            continue
        seen.add(k)
        ev.append(item)
        body = c.partition("\n")[2].partition("\n===父块===\n")[0].strip()
        previews.append(f"[{len(ev)}] {body[:280]}")
    tr = json.loads(trace or "[]")
    tr.append({"round": 1, "stage": "retrieve", "query": query, "hits": len(ev)})
    return {
        "evidence": json.dumps(ev, ensure_ascii=False),
        "preview": "\n\n".join(previews) if previews else "（第 1 轮未检索到资料）",
        "trace": json.dumps(tr, ensure_ascii=False),
    }
'''

CODE_R2_PARSE = r'''
import json, re

def main(raw: str, r1_query: str, orig_query: str, trace: str) -> dict:
    clean = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.S | re.I).strip()
    m = re.search(r"\{.*\}", clean, re.S)
    need_more, next_q, reason = "no", "", "证据已充分"
    if m:
        try:
            d = json.loads(m.group(0))
            suff = bool(d.get("sufficient", True))
            nq = str(d.get("next_query") or "").strip()
            reason = str(d.get("reason") or "")[:60]
            if not suff and nq and nq != r1_query:
                need_more = "yes"
                next_q = nq[:200]
        except Exception:
            pass
    tr = json.loads(trace or "[]")
    tr.append({"round": 2, "stage": "check", "need_more": need_more == "yes", "next_query": next_q, "reason": reason})
    return {"need_more": need_more, "next_query": next_q or orig_query, "trace": json.dumps(tr, ensure_ascii=False)}
'''

CODE_R2_MERGE = r'''
import json

MAX_EVIDENCE = 12

def _cid(c: str) -> str:
    try:
        return str(json.loads((c or "").split("\n", 1)[0]).get("chunk_id") or "")
    except Exception:
        return ""

def main(prev_ev: str, resp: str, query: str, trace: str) -> dict:
    ev = json.loads(prev_ev or "[]")
    seen = {_cid(x.get("content", "")) or x.get("content", "")[:64] for x in ev}
    try:
        res = json.loads(resp or "{}").get("results") or []
    except Exception:
        res = []
    added = 0
    for item in res:
        if len(ev) >= MAX_EVIDENCE:
            break
        c = item.get("content", "")
        k = _cid(c) or c[:64]
        if k in seen:
            continue
        seen.add(k)
        ev.append(item)
        added += 1
    tr = json.loads(trace or "[]")
    tr.append({"round": 2, "stage": "retrieve", "query": query, "hits": len(res), "added": added, "total_evidence": len(ev)})
    return {"evidence": json.dumps(ev, ensure_ascii=False), "trace": json.dumps(tr, ensure_ascii=False)}
'''

CODE_FORMAT_CONTEXT = '''
import json

CONTEXT_MAX_CHARS = 6000


def _label(index: int, m: dict) -> str:
    title = str(m.get("doc_title") or m.get("document_name") or "未知文件").strip("《》")
    parts = [f"[{index}]《{title}》"]
    if m.get("version_label"):
        parts.append(f"（{m['version_label']}）")
    if m.get("article_no"):
        parts.append(str(m["article_no"]))
    page = m.get("page")
    if page not in (None, "", "unknown"):
        parts.append(f"第 {page} 页")
    return "，".join(parts)


def _split(content: str):
    head, _, rest = (content or "").partition("\\n")
    try:
        m = json.loads(head)
    except Exception:
        return {}, content or "", ""
    body, _, parent = rest.partition("\\n===父块===\\n")
    return m, body.strip(), parent.strip()


def main(evidence_json: str) -> dict:
    items = json.loads(evidence_json or "[]")
    pieces, cites, used = [], [], 0
    for index, item in enumerate(items, start=1):
        m, snippet, parent = _split(item.get("content", ""))
        if parent and snippet not in parent:
            snippet = f"{parent}\\n{snippet}"
        block = f"{_label(index, m)}\\n{snippet}"
        if used + len(block) > CONTEXT_MAX_CHARS:
            break
        pieces.append(block)
        used += len(block)
        cites.append({
            "index": index,
            "doc_title": m.get("doc_title") or "未知文件",
            "doc_no": m.get("doc_no") or None,
            "version_label": m.get("version_label") or None,
            "effective_date": m.get("effective_date") or None,
            "article_no": m.get("article_no") or None,
            "page": m.get("page"),
            "document_id": m.get("document_id"),
            "score": (item.get("metadata") or {}).get("score"),
        })
    return {
        "context": "\\n\\n".join(pieces) if pieces else "无可用参考资料",
        "citations": json.dumps(cites, ensure_ascii=False),
        "count": len(pieces),
    }
'''

CODE_POSTPROCESS = f'''
import json, re

REFUSAL = {json.dumps(REFUSAL, ensure_ascii=False)}
DISCLAIMER = {json.dumps(DISCLAIMER, ensure_ascii=False)}
MARKER = "**依据文档**"
PAT = re.compile(r"\\[([0-9][0-9,\\s，]*)\\]")


def _cited(answer: str) -> set:
    out = set()
    for g in PAT.findall(answer or ""):
        for p in re.split(r"[,，\\s]+", g):
            if p.isdigit():
                out.add(int(p))
    return out


def _line(c: dict) -> str:
    title = str(c.get("doc_title") or "未知文件").strip("《》")
    return (f"《{{title}}》｜文号：{{c.get('doc_no') or '未标注'}}｜版本：{{c.get('version_label') or '未标注'}}"
            f"｜生效日期：{{c.get('effective_date') or '未标注'}}")


def main(text: str, citations: str, trace: str) -> dict:
    visible = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S | re.I).strip()
    cites = json.loads(citations or "[]")
    tr = json.loads(trace or "[]")
    if not visible:
        visible = REFUSAL
    refused = visible.startswith(REFUSAL)
    transfer = refused or not cites
    if not refused and cites and MARKER not in visible:
        cited = _cited(visible)
        sel = [c for c in cites if c.get("index") in cited] or cites
        seen, uniq = set(), []
        for c in sel:
            k = c.get("document_id") or c.get("doc_title") or c.get("index")
            if k in seen:
                continue
            seen.add(k)
            uniq.append(c)
        if uniq:
            visible = visible.rstrip() + "\\n\\n---\\n\\n" + MARKER + "\\n\\n" + "\\n".join(
                f"{{i}}. {{_line(c)}}" for i, c in enumerate(uniq, start=1))
    if transfer:
        visible += "\\n\\n> 未找到可核验依据，可点击「转人工」提交问题。"
    visible += "\\n\\n> " + DISCLAIMER
    tr.append({{"round": 3, "stage": "answer", "refused": refused, "citations": len(cites)}})
    return {{"answer": visible, "transfer_required": "yes" if transfer else "no",
             "decision_trace": json.dumps(tr, ensure_ascii=False)}}
'''


def node(nid, data, x, y=300, h=90):
    return {"id": nid, "type": "custom", "data": {"desc": "", "selected": False, **data},
            "position": {"x": x, "y": y}, "positionAbsolute": {"x": x, "y": y},
            "height": h, "width": 244, "sourcePosition": "right", "targetPosition": "left", "selected": False}


def edge(src, tgt, st, tt, handle="source"):
    return {"id": f"{src}-{handle}-{tgt}-target", "source": src, "sourceHandle": handle, "target": tgt,
            "targetHandle": "target", "type": "custom", "zIndex": 0,
            "data": {"isInIteration": False, "isInLoop": False, "sourceType": st, "targetType": tt}}


def code(nid, title, src, variables, outputs, x, y=300):
    return node(nid, {"type": "code", "title": title, "code_language": "python3", "code": src.strip() + "\n",
                      "variables": [{"variable": v, "value_selector": sel} for v, sel in variables],
                      "outputs": {k: {"type": t, "children": None} for k, t in outputs.items()}}, x, y)


def llm(nid, title, system, user, x, y=300, memory=None, max_tokens=1500, temperature=0.1):
    d = {"type": "llm", "title": title,
         "model": {"provider": LLM_PROVIDER, "name": LLM_NAME, "mode": "chat",
                   "completion_params": {"temperature": temperature, "max_tokens": max_tokens}},
         "prompt_template": [{"role": "system", "text": system}, {"role": "user", "text": user}],
         "context": {"enabled": False, "variable_selector": []},
         "vision": {"enabled": False}}
    if memory:
        d["memory"] = memory
    return node(nid, d, x, y, 98)


def kr(nid, title, ds, q_sel, x, y):
    return node(nid, {
        "type": "knowledge-retrieval", "title": title, "dataset_ids": [ds],
        "query_variable_selector": q_sel, "retrieval_mode": "multiple",
        "multiple_retrieval_config": {"top_k": 50, "score_threshold": None, "reranking_enable": False,
                                      "reranking_mode": "reranking_model"},
        "metadata_filtering_mode": "disabled"}, x, y, 92)


def ifelse(nid, title, cases, x, y=300):
    return node(nid, {"type": "if-else", "title": title, "cases": [
        {"case_id": cid, "id": cid, "logical_operator": "and",
         "conditions": [{"id": f"{cid}-c", "varType": vt, "variable_selector": sel,
                         "comparison_operator": op, "value": val}]} for cid, sel, op, val, vt in cases]}, x, y, 126)


def http(nid, title, path, body_var, x, y=300):
    return node(nid, {"type": "http-request", "title": title, "method": "post",
                      "url": "{{#env.GATEWAY_URL#}}" + path,
                      "authorization": {"type": "no-auth", "config": None},
                      "headers": "Authorization:Bearer {{#env.GATEWAY_KEY#}}\nContent-Type:application/json",
                      "params": "", "body": {"type": "raw-text", "data": [{"id": nid + "-b", "type": "text", "key": "", "value": body_var}]},
                      "timeout": {"max_connect_timeout": 10, "max_read_timeout": 120, "max_write_timeout": 30},
                      "ssl_verify": True, "variables": [],
                      "retry_config": {"retry_enabled": True, "max_retries": 2, "retry_interval": 500}}, x, y, 120)


nodes, edges = [], []
X = lambda i: 30 + i * 300
MEM2 = {"role_prefix": {"user": "", "assistant": ""}, "window": {"enabled": True, "size": 2}, "query_prompt_template": ""}
MEM5 = {"role_prefix": {"user": "", "assistant": ""}, "window": {"enabled": True, "size": 5}, "query_prompt_template": ""}

# 0) Start + Intent routing
nodes.append(node("start", {"type": "start", "title": "开始", "variables": [
    {"variable": "kb", "label": "知识库", "type": "select", "required": True,
     "options": ["学生管理规定", "综合类文件汇编"], "default": "学生管理规定"},
    {"variable": "role", "label": "用户角色", "type": "select", "required": False,
     "options": ["admin", "dept_admin", "staff", "student"], "default": "admin"},
    {"variable": "department_id", "label": "部门ID", "type": "text-input", "required": False, "default": ""},
    {"variable": "now", "label": "检索基准时间(可选ISO)", "type": "text-input", "required": False, "default": ""}]}, X(0)))
nodes.append(llm("intent_llm", "意图识别", INTENT_SYSTEM_PROMPT, "{{#sys.query#}}\n/no_think", X(1), 300, memory=MEM2, max_tokens=32, temperature=0))
nodes.append(code("parse_intent", "解析意图", CODE_PARSE_INTENT, [("raw", ["intent_llm", "text"])], {"intent": "string", "trace": "string"}, X(2), 300))
nodes.append(ifelse("if_intent", "是否闲聊?", [("true", ["parse_intent", "intent"], "is", "chat", "string")], X(3), 300))
# Chat branch (no retrieval)
nodes.append(llm("chat_llm", "直接交流回复", CHAT_DIRECT_PROMPT, "{{#sys.query#}}\n/no_think", X(4), 60, memory=MEM5, max_tokens=600, temperature=0.3))
nodes.append(code("chat_post", "交流后处理", CODE_CHAT_POST, [("text", ["chat_llm", "text"]), ("trace", ["parse_intent", "trace"])], {"answer": "string", "decision_trace": "string"}, X(5), 60))
nodes.append(node("ans_chat", {"type": "answer", "title": "交流回复", "answer": "{{#chat_post.answer#}}"}, X(6), 60, 104))

# 1) Round 1: Plan -> Clarify or Retrieve
nodes.append(llm("r1_plan", "第1轮·检索规划", R1_PLAN_PROMPT, "{{#sys.query#}}\n/no_think", X(4), 340, memory=MEM2, max_tokens=160, temperature=0))
nodes.append(code("r1_parse", "解析第1轮决策", CODE_R1_PARSE,
                  [("raw", ["r1_plan", "text"]), ("orig_query", ["sys", "query"]), ("trace", ["parse_intent", "trace"])],
                  {"action": "string", "query": "string", "clarify_q": "string", "trace": "string"}, X(5), 340))
nodes.append(ifelse("if_r1", "需要澄清?", [("true", ["r1_parse", "action"], "is", "clarify", "string")], X(6), 340))
nodes.append(node("ans_clarify", {"type": "answer", "title": "澄清反问", "answer": "{{#r1_parse.clarify_q#}}"}, X(7), 160, 104))

nodes.append(ifelse("if_kb1", "第1轮·选库", [("true", ["start", "kb"], "is", "学生管理规定", "string")], X(7), 380))
nodes.append(kr("kr3_r1", "第1轮·检索学生管理规定", DS3, ["r1_parse", "query"], X(8), 280))
nodes.append(kr("kr4_r1", "第1轮·检索综合类文件", DS4, ["r1_parse", "query"], X(8), 480))
nodes.append(node("r1_agg", {"type": "variable-aggregator", "title": "第1轮向量结果", "output_type": "array[object]",
                             "variables": [["kr3_r1", "result"], ["kr4_r1", "result"]]}, X(9), 380))
nodes.append(code("r1_hy_body", "第1轮混合请求体", CODE_HY_BODY,
                  [("query", ["r1_parse", "query"]), ("kb", ["start", "kb"]), ("vector", ["r1_agg", "output"]),
                   ("role", ["start", "role"]), ("department_id", ["start", "department_id"]), ("now", ["start", "now"])],
                  {"body": "string"}, X(10), 380))
nodes.append(http("r1_hy", "第1轮·BM25+RRF+精排", "/v1/hybrid", "{{#r1_hy_body.body#}}", X(11), 380))
nodes.append(code("r1_merge", "第1轮证据入池", CODE_R1_MERGE,
                  [("resp", ["r1_hy", "body"]), ("query", ["r1_parse", "query"]), ("trace", ["r1_parse", "trace"])],
                  {"evidence": "string", "preview": "string", "trace": "string"}, X(12), 380))

# 2) Round 2: Check evidence -> optional second retrieval
nodes.append(llm("r2_check", "第2轮·证据评估", R2_CHECK_PROMPT,
                 "用户问题：{{#sys.query#}}\n第1轮检索词：{{#r1_parse.query#}}\n\n第1轮资料摘要：\n{{#r1_merge.preview#}}\n/no_think",
                 X(13), 380, max_tokens=180, temperature=0))
nodes.append(code("r2_parse", "解析第2轮决策", CODE_R2_PARSE,
                  [("raw", ["r2_check", "text"]), ("r1_query", ["r1_parse", "query"]),
                   ("orig_query", ["sys", "query"]), ("trace", ["r1_merge", "trace"])],
                  {"need_more": "string", "next_query": "string", "trace": "string"}, X(14), 380))
nodes.append(ifelse("if_r2", "需要补检索?", [("true", ["r2_parse", "need_more"], "is", "yes", "string")], X(15), 380))

nodes.append(ifelse("if_kb2", "第2轮·选库", [("true", ["start", "kb"], "is", "学生管理规定", "string")], X(16), 240))
nodes.append(kr("kr3_r2", "第2轮·检索学生管理规定", DS3, ["r2_parse", "next_query"], X(17), 140))
nodes.append(kr("kr4_r2", "第2轮·检索综合类文件", DS4, ["r2_parse", "next_query"], X(17), 340))
nodes.append(node("r2_agg", {"type": "variable-aggregator", "title": "第2轮向量结果", "output_type": "array[object]",
                             "variables": [["kr3_r2", "result"], ["kr4_r2", "result"]]}, X(18), 240))
nodes.append(code("r2_hy_body", "第2轮混合请求体", CODE_HY_BODY,
                  [("query", ["r2_parse", "next_query"]), ("kb", ["start", "kb"]), ("vector", ["r2_agg", "output"]),
                   ("role", ["start", "role"]), ("department_id", ["start", "department_id"]), ("now", ["start", "now"])],
                  {"body": "string"}, X(19), 240))
nodes.append(http("r2_hy", "第2轮·BM25+RRF+精排", "/v1/hybrid", "{{#r2_hy_body.body#}}", X(20), 240))
nodes.append(code("r2_merge", "第2轮证据合并", CODE_R2_MERGE,
                  [("prev_ev", ["r1_merge", "evidence"]), ("resp", ["r2_hy", "body"]),
                   ("query", ["r2_parse", "next_query"]), ("trace", ["r2_parse", "trace"])],
                  {"evidence": "string", "trace": "string"}, X(21), 240))

# Merge R1/R2 outputs
nodes.append(node("ev_agg", {"type": "variable-aggregator", "title": "汇总证据池", "output_type": "string",
                             "variables": [["r2_merge", "evidence"], ["r1_merge", "evidence"]]}, X(22), 340))
nodes.append(node("tr_agg", {"type": "variable-aggregator", "title": "汇总决策轨迹", "output_type": "string",
                             "variables": [["r2_merge", "trace"], ["r2_parse", "trace"]]}, X(22), 480))

# 3) Round 3: Forced Final Answer
nodes.append(code("fmt", "拼接上下文与引用", CODE_FORMAT_CONTEXT, [("evidence_json", ["ev_agg", "output"])],
                  {"context": "string", "citations": "string", "count": "number"}, X(23), 380))
nodes.append(ifelse("if_hit", "有检索结果?", [("true", ["fmt", "count"], ">", "0", "number")], X(24), 380))
nodes.append(node("ans_refuse", {"type": "answer", "title": "拒答",
                                 "answer": REFUSAL + "\n\n> 未找到可核验依据，可点击「转人工」提交问题。\n\n> " + DISCLAIMER},
                  X(25), 540, 104))
nodes.append(llm("gen", "第3轮·生成最终回答", AGENT_FINAL_SYSTEM_PROMPT,
                 "参考资料：\n{{#fmt.context#}}\n\n用户问题：{{#sys.query#}}" + ("" if THINK else "\n/no_think"),
                 X(25), 300, memory=MEM5, max_tokens=(8000 if THINK else 1500), temperature=0.1))
nodes.append(code("post", "引用校验与依据块", CODE_POSTPROCESS,
                  [("text", ["gen", "text"]), ("citations", ["fmt", "citations"]), ("trace", ["tr_agg", "output"])],
                  {"answer": "string", "transfer_required": "string", "decision_trace": "string"}, X(26), 300))
nodes.append(node("ans", {"type": "answer", "title": "最终回复", "answer": "{{#post.answer#}}"}, X(27), 300, 104))

edges += [
    edge("start", "intent_llm", "start", "llm"),
    edge("intent_llm", "parse_intent", "llm", "code"),
    edge("parse_intent", "if_intent", "code", "if-else"),
    edge("if_intent", "chat_llm", "if-else", "llm", "true"),
    edge("chat_llm", "chat_post", "llm", "code"),
    edge("chat_post", "ans_chat", "code", "answer"),
    edge("if_intent", "r1_plan", "if-else", "llm", "false"),
    edge("r1_plan", "r1_parse", "llm", "code"),
    edge("r1_parse", "if_r1", "code", "if-else"),
    edge("if_r1", "ans_clarify", "if-else", "answer", "true"),
    edge("if_r1", "if_kb1", "if-else", "if-else", "false"),
    edge("if_kb1", "kr3_r1", "if-else", "knowledge-retrieval", "true"),
    edge("if_kb1", "kr4_r1", "if-else", "knowledge-retrieval", "false"),
    edge("kr3_r1", "r1_agg", "knowledge-retrieval", "variable-aggregator"),
    edge("kr4_r1", "r1_agg", "knowledge-retrieval", "variable-aggregator"),
    edge("r1_agg", "r1_hy_body", "variable-aggregator", "code"),
    edge("r1_hy_body", "r1_hy", "code", "http-request"),
    edge("r1_hy", "r1_merge", "http-request", "code"),
    edge("r1_merge", "r2_check", "code", "llm"),
    edge("r2_check", "r2_parse", "llm", "code"),
    edge("r2_parse", "if_r2", "code", "if-else"),
    edge("if_r2", "if_kb2", "if-else", "if-else", "true"),
    edge("if_kb2", "kr3_r2", "if-else", "knowledge-retrieval", "true"),
    edge("if_kb2", "kr4_r2", "if-else", "knowledge-retrieval", "false"),
    edge("kr3_r2", "r2_agg", "knowledge-retrieval", "variable-aggregator"),
    edge("kr4_r2", "r2_agg", "knowledge-retrieval", "variable-aggregator"),
    edge("r2_agg", "r2_hy_body", "variable-aggregator", "code"),
    edge("r2_hy_body", "r2_hy", "code", "http-request"),
    edge("r2_hy", "r2_merge", "http-request", "code"),
    edge("r2_merge", "ev_agg", "code", "variable-aggregator"),
    edge("r2_merge", "tr_agg", "code", "variable-aggregator"),
    edge("if_r2", "ev_agg", "if-else", "variable-aggregator", "false"),
    edge("if_r2", "tr_agg", "if-else", "variable-aggregator", "false"),
    edge("ev_agg", "fmt", "variable-aggregator", "code"),
    edge("tr_agg", "fmt", "variable-aggregator", "code"),
    edge("fmt", "if_hit", "code", "if-else"),
    edge("if_hit", "gen", "if-else", "llm", "true"),
    edge("if_hit", "ans_refuse", "if-else", "answer", "false"),
    edge("gen", "post", "llm", "code"),
    edge("post", "ans", "code", "answer"),
]

dsl = {
    "version": "0.7.0", "kind": "app",
    "app": {"name": "校园RAG-深度问答", "mode": "advanced-chat", "icon": "🧠", "icon_background": "#EDE9FE",
            "icon_type": "emoji", "use_icon_as_answer_icon": False,
            "description": "复现基于 LangChain 的校园 RAG 三轮深度问答（Agentic）：意图识别（闲聊免检索 / KB 必检索）→ 第1轮规划与ACL混合检索 → 第2轮证据评估与补检索 → 第3轮强制基于证据作答并输出决策轨迹。"},
    "dependencies": [],
    "workflow": {
        "conversation_variables": [],
        "environment_variables": [
            {"id": "env-gw-url", "name": "GATEWAY_URL", "value": os.environ.get("GATEWAY_BASE", "__GATEWAY_URL__"), "value_type": "string", "description": "AutoDL 模型网关地址（不含 /v1）"},
            {"id": "env-gw-key", "name": "GATEWAY_KEY", "value": os.environ.get("GATEWAY_KEY", "__GATEWAY_KEY__"), "value_type": "secret", "description": "模型网关密钥"}],
        "features": {
            "file_upload": {"enabled": False}, "opening_statement": "你好，我是校园知识库深度问答助手，支持多轮检索与证据核验。",
            "retriever_resource": {"enabled": True}, "sensitive_word_avoidance": {"enabled": False},
            "speech_to_text": {"enabled": False}, "suggested_questions": [
                "你好，你能做什么？", "学生旷课多少学时会被退学？", "同时获得多项科研奖励时如何计分？"],
            "suggested_questions_after_answer": {"enabled": False},
            "text_to_speech": {"enabled": False, "language": "", "voice": ""}},
        "graph": {"nodes": nodes, "edges": edges, "viewport": {"x": 0, "y": 0, "zoom": 0.5}},
    },
}
with open(OUT, "w", encoding="utf-8") as f:
    yaml.safe_dump(dsl, f, allow_unicode=True, sort_keys=False, width=10000)
print("written", OUT, len(nodes), "nodes", len(edges), "edges")
