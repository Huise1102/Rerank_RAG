"""Generate Dify Chatflow DSL replicating the campus RAG fixed pipeline (fast mode).
Source of truth: backend/src/generation/chain.py and services/chat_service.py."""
import json, os, sys, yaml

STATE = r"C:\Users\98429\.gemini\antigravity\brain\96c2f092-e100-4267-b889-15052768ca54\scratch\dify_state.json"
OUT = sys.argv[1] if len(sys.argv) > 1 else "校园RAG-固定编排.yml"
state = json.load(open(STATE, encoding="utf-8"))
DS3, DS4 = state["dataset_kb3"], state["dataset_kb4"]

LLM_PROVIDER = "langgenius/openai_api_compatible/openai_api_compatible"
LLM_NAME = "qwen3-30b-a3b"
RERANK = {"reranking_provider_name": LLM_PROVIDER, "reranking_model_name": "bge-reranker-v2-m3"}

# ---- verbatim from chain.py
REFUSAL = "根据现有知识库无法确定，本问题未找到可核验的制度依据。"
DISCLAIMER = "本回答由系统根据知识库自动生成，仅供参考，具体以正式文件为准。"
SYSTEM_PROMPT = (
    "你是校园知识库问答助手，只能依据提供的参考资料回答问题。"
    "回答必须逐条标注引用编号，编号与参考资料序号一致，例如 [1]、[2]。"
    "回答前先通读全部参考资料：表格行、逐条说明、括号补充同样属于有效依据，"
    "不要因为结论藏在表格或说明条目中就判定为未找到。"
    "只有当所有参考资料都与问题无关时，才说明未找到依据，不得编造条款、数字或办理时限。"
    "若问题点名了书名号内的文件、附件号或表号，以该文件或该表的条款为准；"
    "其他文件里的同名条款只能作为对照，不得替代点名文件的口径。"
    "引用表格数据时先确认表名与问题对象一致，不同表的分值不可混用；"
    "涉及比例、扣减或折算时，先写出计算式再给出结果。"
    "回答使用简体中文，并用 Markdown 组织：先用一句话给出结论，再用小标题分区，"
    "依据与步骤用有序列表或表格呈现，涉及条件、材料、时限时逐条列出；"
    "引用编号紧跟在对应内容之后。不要重复问题，不要写客套话，保持结构清晰、内容简洁。"
)
FAST_MODE_RULE = (
    "当前为快速检索模式：若用户问题与校园制度无关（寒暄、问候、致谢、闲聊、"
    "询问你是谁或你能做什么等），不要依据参考资料作答，也不要寒暄，"
    f"直接原样输出：{REFUSAL}"
)
REWRITE_SYSTEM_PROMPT = (
    "你是多轮对话的问题改写器。根据最近对话，把用户最新一句改写成不依赖上下文、"
    "可以独立理解的问题。\n"
    "规则：\n"
    "1. 若最新一句本身完整、主题明确，原样输出，不要改写，不要扩写。\n"
    "2. 若最新一句省略了指代（如「详细说说」「展开第三点」「那第二条呢」「这个怎么算」），"
    "用最近对话补全主题，改写成完整问题。\n"
    "3. 若无法判断指代对象，原样输出。\n"
    "4. 若最新一句含「第X点/第X条/第二点」等编号，必须先在最近一条助手回答中"
    "找到对应编号的内容，改写时带上该编号的要点，不得换成其他主题。\n"
    "只输出改写后的问题，不要解释，不要加任何前缀。"
)
REWRITE_MARKERS = ["这个", "那个", "它", "上述", "前面", "刚才", "上面", "第三点", "第二条",
                   "呢", "详细", "展开", "说说", "继续", "再说"]
CONTEXT_MAX_CHARS = 6000

# ---- code nodes (python3, run in dify-sandbox)
CODE_NEED_REWRITE = f'''
import re

MARKERS = {json.dumps(REWRITE_MARKERS, ensure_ascii=False)}

def main(query: str, dialogue_count: int) -> dict:
    """与 chat_service._needs_rewrite 一致：有历史且问题含指代/过短时才改写。"""
    text = re.sub(r"\\s+", "", query or "")
    need = bool(text) and int(dialogue_count or 0) > 0 and (len(text) <= 8 or any(m in text for m in MARKERS))
    return {{"need": "yes" if need else "no"}}
'''

CODE_CLEAN_REWRITE = '''
import re

def main(text: str, query: str) -> dict:
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S | re.I).strip().strip('"“”').strip()
    return {"question": (t[:200] if t else query)}
'''

CODE_FORMAT_CONTEXT = f'''
import json

CONTEXT_MAX_CHARS = {CONTEXT_MAX_CHARS}


def _meta(item: dict) -> dict:
    m = dict(item.get("metadata") or {{}})
    m.update(m.get("doc_metadata") or {{}})
    return m


def _label(index: int, m: dict) -> str:
    title = str(m.get("doc_title") or m.get("document_name") or "未知文件").strip("《》")
    parts = [f"[{{index}}]《{{title}}》"]
    if m.get("version_label"):
        parts.append(f"（{{m['version_label']}}）")
    if m.get("article_no"):
        parts.append(str(m["article_no"]))
    page = m.get("page")
    if page not in (None, "", "unknown"):
        parts.append(f"第 {{page}} 页")
    return "，".join(parts)


def _split(content: str) -> tuple[dict, str, str]:
    """分段内容格式：首行 JSON 元信息；正文；可选 ===父块=== 后接父块文本。"""
    head, _, rest = (content or "").partition("\\n")
    try:
        m = json.loads(head)
    except Exception:
        return {{}}, content or "", ""
    body, _, parent = rest.partition("\\n===父块===\\n")
    return m, body.strip(), parent.strip()


def main(result: list) -> dict:
    pieces, cites, used = [], [], 0
    for index, item in enumerate(result or [], start=1):
        seg_meta, snippet, parent = _split(item.get("content", ""))
        m = _meta(item)
        m.update(seg_meta)
        if parent and snippet not in parent:
            snippet = f"{{parent}}\\n{{snippet}}"
        block = f"{{_label(index, m)}}\\n{{snippet}}"
        if used + len(block) > CONTEXT_MAX_CHARS:
            break
        pieces.append(block)
        used += len(block)
        cites.append({{
            "index": index,
            "doc_title": m.get("doc_title") or m.get("document_name"),
            "doc_no": m.get("doc_no") or None,
            "version_label": m.get("version_label") or None,
            "effective_date": m.get("effective_date") or None,
            "article_no": m.get("article_no") or None,
            "page": m.get("page"),
            "document_id": m.get("document_id"),
            "score": (item.get("metadata") or {{}}).get("score"),
        }})
    return {{
        "context": "\\n\\n".join(pieces) if pieces else "无可用参考资料",
        "citations": json.dumps(cites, ensure_ascii=False),
        "count": len(pieces),
    }}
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


def main(text: str, citations: str) -> dict:
    visible = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S | re.I).strip()
    cites = json.loads(citations or "[]")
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
    return {{"answer": visible, "transfer_required": "yes" if transfer else "no"}}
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


def llm(nid, title, system, user, x, y=300, memory=None, context=None, max_tokens=1500, temperature=0.1):
    d = {"type": "llm", "title": title,
         "model": {"provider": LLM_PROVIDER, "name": LLM_NAME, "mode": "chat",
                   "completion_params": {"temperature": temperature, "max_tokens": max_tokens}},
         "prompt_template": [{"role": "system", "text": system}, {"role": "user", "text": user}],
         "context": context or {"enabled": False, "variable_selector": []},
         "vision": {"enabled": False}}
    if memory:
        d["memory"] = memory
    return node(nid, d, x, y, 98)


def kr(nid, title, ds, x, y):
    return node(nid, {
        "type": "knowledge-retrieval", "title": title, "dataset_ids": [ds],
        "query_variable_selector": ["q_agg", "output"], "retrieval_mode": "multiple",
        "multiple_retrieval_config": {"top_k": 50, "score_threshold": None, "reranking_enable": False,
                                      "reranking_mode": "reranking_model"},
        "metadata_filtering_mode": "disabled"}, x, y, 92)


def ifelse(nid, title, cases, x, y=300):
    return node(nid, {"type": "if-else", "title": title, "cases": [
        {"case_id": cid, "id": cid, "logical_operator": "and",
         "conditions": [{"id": f"{cid}-c", "varType": vt, "variable_selector": sel,
                         "comparison_operator": op, "value": val}]} for cid, sel, op, val, vt in cases]}, x, y, 126)


CODE_BM25_BODY = """
import json

def main(query: str, kb: str) -> dict:
    return {"body": json.dumps({"kb": kb, "query": query, "top_k": 50}, ensure_ascii=False)}
"""

CODE_FUSE = """
import json

W_VEC, W_BM25, RRF_C, KEEP = 0.5, 0.5, 60, 12   # 与原项目 EnsembleRetriever(weights=0.5/0.5, c=rrf_k=60)、RERANK_INPUT_K=12 一致


def _cid(content: str):
    try:
        return json.loads((content or "").split("\\n", 1)[0]).get("chunk_id")
    except Exception:
        return None


def _body(content: str) -> str:
    head, _, rest = (content or "").partition("\\n")
    return rest.partition("\\n===父块===\\n")[0].strip() or content


def main(vector: list, bm25: str, query: str) -> dict:
    try:
        bm = (json.loads(bm25).get("results") or [])
    except Exception:
        bm = []
    score, store = {}, {}
    for rank, item in enumerate(vector or [], start=1):
        c = item.get("content", "")
        k = _cid(c) or c[:80]
        score[k] = score.get(k, 0.0) + W_VEC / (rank + RRF_C)
        store.setdefault(k, c)
    for rank, item in enumerate(bm, start=1):
        c = item.get("content", "")
        k = item.get("chunk_id") or _cid(c) or c[:80]
        score[k] = score.get(k, 0.0) + W_BM25 / (rank + RRF_C)
        store.setdefault(k, c)
    top = sorted(score, key=score.get, reverse=True)[:KEEP]
    docs = [{"content": store[k], "metadata": {"score": round(score[k], 6)}} for k in top]
    payload = {"query": query, "documents": [_body(d["content"]) for d in docs], "top_n": 5}
    return {"docs": docs, "rerank_body": json.dumps(payload, ensure_ascii=False)}
"""

CODE_PICK = """
import json

def main(docs: list, rerank: str) -> dict:
    try:
        res = json.loads(rerank).get("results") or []
        out = []
        for r in res[:5]:
            d = dict(docs[r["index"]])
            d["metadata"] = {"score": round(float(r.get("relevance_score", 0)), 4)}
            out.append(d)
    except Exception:
        out = list(docs or [])[:5]   # 精排不可用时退化为融合顺序
    return {"result": out}
"""


def http(nid, title, path, body_var, x, y=300):
    return node(nid, {"type": "http-request", "title": title, "method": "post",
                      "url": "{{#env.GATEWAY_URL#}}" + path,
                      "authorization": {"type": "no-auth", "config": None},
                      "headers": "Authorization:Bearer {{#env.GATEWAY_KEY#}}\nContent-Type:application/json",
                      "params": "", "body": {"type": "raw-text", "data": [{"id": nid + "-b", "type": "text", "key": "", "value": body_var}]},
                      "timeout": {"max_connect_timeout": 10, "max_read_timeout": 120, "max_write_timeout": 30},
                      "ssl_verify": True, "variables": [],
                      "retry_config": {"retry_enabled": True, "max_retries": 2, "retry_interval": 500}}, x, y, 120)

HYBRID_POST = os.environ.get("HYBRID_POST", "0") == "1"
THINK = os.environ.get("QWEN_THINK", "0") == "1"   # 1 = 生成节点开启 Qwen3 思考（去掉 /no_think，输出预算放宽到 8000）
# HYBRID_POST: 1 = 复用原项目 Canonicalize + Pinpoint + MetadataBoostReranker

CODE_HY_BODY = """
import json

def main(query: str, kb: str, vector: list, role: str, department_id: str, now: str) -> dict:
    texts = [str(item.get("content") or "") for item in (vector or [])]
    dept = int(str(department_id).strip()) if str(department_id or "").strip().isdigit() else None
    payload = {
        "kb": kb, "query": query, "vector": texts, "bm25_k": 50, "rrf_k": 60,
        "keep": 12, "top_n": 5, "post": %s,
        "role": (role or "admin").strip() or "admin",
        "department_id": dept,
        "now": (now or "").strip() or None,
    }
    return {"body": json.dumps(payload, ensure_ascii=False)}
""" % ("True" if HYBRID_POST else "False")

CODE_HY_PICK = """
import json

def main(resp: str) -> dict:
    try:
        data = json.loads(resp or "{}")
    except Exception:
        data = {}
    return {"result": data.get("results") or [], "unmatched": int(data.get("vector_unmatched") or 0)}
"""

nodes, edges = [], []
X = lambda i: 30 + i * 300

nodes.append(node("start", {"type": "start", "title": "开始", "variables": [
    {"variable": "kb", "label": "知识库", "type": "select", "required": True,
     "options": ["学生管理规定", "综合类文件汇编"], "default": "学生管理规定"},
    {"variable": "role", "label": "用户角色", "type": "select", "required": False,
     "options": ["admin", "dept_admin", "staff", "student"], "default": "admin"},
    {"variable": "department_id", "label": "部门ID", "type": "text-input", "required": False, "default": ""},
    {"variable": "now", "label": "检索基准时间(可选ISO)", "type": "text-input", "required": False, "default": ""}]}, X(0)))
# 1) 追问改写（与原 _rewrite_question 一致）
nodes.append(code("need_rw", "是否需要改写", CODE_NEED_REWRITE,
                  [("query", ["sys", "query"]), ("dialogue_count", ["sys", "dialogue_count"])], {"need": "string"}, X(1)))
nodes.append(ifelse("if_rw", "需要改写?", [("true", ["need_rw", "need"], "is", "yes", "string")], X(2)))
nodes.append(llm("rw_llm", "追问改写", REWRITE_SYSTEM_PROMPT, "{{#sys.query#}}\n/no_think", X(3), 180,
                 memory={"role_prefix": {"user": "", "assistant": ""}, "window": {"enabled": True, "size": 2},
                         "query_prompt_template": ""}, max_tokens=64, temperature=0))
nodes.append(code("rw_clean", "改写清洗", CODE_CLEAN_REWRITE,
                  [("text", ["rw_llm", "text"]), ("query", ["sys", "query"])], {"question": "string"}, X(4), 180))
nodes.append(node("q_agg", {"type": "variable-aggregator", "title": "检索问题", "output_type": "string",
                            "variables": [["rw_clean", "question"], ["sys", "query"]]}, X(5)))
# 2) 选库 + 混合检索 + 精排 Top5
nodes.append(ifelse("if_kb", "选择知识库", [("true", ["start", "kb"], "is", "学生管理规定", "string")], X(8)))
nodes.append(kr("kr3", "检索·学生管理规定", DS3, X(9), 180))
nodes.append(kr("kr4", "检索·综合类文件汇编", DS4, X(9), 420))
nodes.append(node("r_agg", {"type": "variable-aggregator", "title": "检索结果", "output_type": "array[object]",
                            "variables": [["kr3", "result"], ["kr4", "result"]]}, X(10)))
nodes.append(code("hy_body", "混合检索请求体", CODE_HY_BODY, [
    ("query", ["q_agg", "output"]), ("kb", ["start", "kb"]), ("vector", ["r_agg", "output"]),
    ("role", ["start", "role"]), ("department_id", ["start", "department_id"]), ("now", ["start", "now"])],
    {"body": "string"}, X(11), 300))
nodes.append(http("hybrid", "BM25+RRF+精排(网关)", "/v1/hybrid", "{{#hy_body.body#}}", X(12), 300))
nodes.append(code("hy_pick", "解析 Top5", CODE_HY_PICK, [("resp", ["hybrid", "body"])], {"result": "array[object]", "unmatched": "number"}, X(13), 300))
# 3) 拼上下文
nodes.append(code("fmt", "拼接上下文与引用", CODE_FORMAT_CONTEXT, [("result", ["hy_pick", "result"])],
                  {"context": "string", "citations": "string", "count": "number"}, X(14)))
nodes.append(ifelse("if_hit", "有检索结果?", [("true", ["fmt", "count"], ">", "0", "number")], X(15)))
nodes.append(node("ans_refuse", {"type": "answer", "title": "拒答",
                                 "answer": REFUSAL + "\n\n> 未找到可核验依据，可点击「转人工」提交问题。\n\n> " + DISCLAIMER},
                  X(16), 460, 104))
# 4) 生成（原 SYSTEM_PROMPT + FAST_MODE_RULE，HUMAN_TEMPLATE + /no_think，记忆 5 轮）
nodes.append(llm("gen", "生成回答", SYSTEM_PROMPT + FAST_MODE_RULE,
                 "参考资料：\n{{#fmt.context#}}\n\n用户问题：{{#q_agg.output#}}" + ("" if THINK else "\n/no_think"), X(16), 200, max_tokens=(8000 if THINK else 1500),
                 memory={"role_prefix": {"user": "", "assistant": ""}, "window": {"enabled": True, "size": 5},
                         "query_prompt_template": ""}))
nodes.append(code("post", "引用校验与依据块", CODE_POSTPROCESS,
                  [("text", ["gen", "text"]), ("citations", ["fmt", "citations"])],
                  {"answer": "string", "transfer_required": "string"}, X(17), 200))
nodes.append(node("ans", {"type": "answer", "title": "回复", "answer": "{{#post.answer#}}"}, X(18), 200, 104))

edges += [
    edge("start", "need_rw", "start", "code"), edge("need_rw", "if_rw", "code", "if-else"),
    edge("if_rw", "rw_llm", "if-else", "llm", "true"), edge("if_rw", "q_agg", "if-else", "variable-aggregator", "false"),
    edge("rw_llm", "rw_clean", "llm", "code"), edge("rw_clean", "q_agg", "code", "variable-aggregator"),
    edge("q_agg", "if_kb", "variable-aggregator", "if-else"),
    edge("if_kb", "kr3", "if-else", "knowledge-retrieval", "true"), edge("if_kb", "kr4", "if-else", "knowledge-retrieval", "false"),
    edge("kr3", "r_agg", "knowledge-retrieval", "variable-aggregator"), edge("kr4", "r_agg", "knowledge-retrieval", "variable-aggregator"),
    edge("r_agg", "hy_body", "variable-aggregator", "code"), edge("hy_body", "hybrid", "code", "http-request"),
    edge("hybrid", "hy_pick", "http-request", "code"), edge("hy_pick", "fmt", "code", "code"), edge("fmt", "if_hit", "code", "if-else"),
    edge("if_hit", "gen", "if-else", "llm", "true"), edge("if_hit", "ans_refuse", "if-else", "answer", "false"),
    edge("gen", "post", "llm", "code"), edge("post", "ans", "code", "answer"),
]

dsl = {
    "version": "0.7.0", "kind": "app",
    "app": {"name": "校园RAG-固定编排", "mode": "advanced-chat", "icon": "🎓", "icon_background": "#E0F2FE",
            "icon_type": "emoji", "use_icon_as_answer_icon": False,
            "description": "复现基于 LangChain 的校园 RAG 快速问答：追问改写 → 向量Top50(Dify) ‖ jieba-BM25 Top50 → RRF(k=60)取12 → [Canonicalize+Pinpoint] → bge-reranker 精排Top5 → 原提示词生成 → 引用校验/依据块/拒答。"},
    "dependencies": [],
    "workflow": {
        "conversation_variables": [],
        "environment_variables": [
            {"id": "env-gw-url", "name": "GATEWAY_URL", "value": os.environ.get("GATEWAY_BASE", "__GATEWAY_URL__"), "value_type": "string", "description": "AutoDL 模型网关地址（不含 /v1）"},
            {"id": "env-gw-key", "name": "GATEWAY_KEY", "value": os.environ.get("GATEWAY_KEY", "__GATEWAY_KEY__"), "value_type": "secret", "description": "模型网关密钥"}],
        "features": {
            "file_upload": {"enabled": False}, "opening_statement": "你好，我是校园知识库问答助手。请先选择知识库，再提问校园制度相关问题。",
            "retriever_resource": {"enabled": True}, "sensitive_word_avoidance": {"enabled": False},
            "speech_to_text": {"enabled": False}, "suggested_questions": [
                "学生旷课多少学时会被退学？", "学业警示的条件是什么？", "留学宿院奖学金的评定标准是什么？"],
            "suggested_questions_after_answer": {"enabled": False},
            "text_to_speech": {"enabled": False, "language": "", "voice": ""}},
        "graph": {"nodes": nodes, "edges": edges, "viewport": {"x": 0, "y": 0, "zoom": 0.6}},
    },
}
with open(OUT, "w", encoding="utf-8") as f:
    yaml.safe_dump(dsl, f, allow_unicode=True, sort_keys=False, width=10000)
print("written", OUT, len(nodes), "nodes", len(edges), "edges")
