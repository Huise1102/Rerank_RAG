"""Convert an exported campus-RAG chunk into a Dify segment.

Segment content layout (parsed by the chatflow "拼接上下文与引用" code node):
    line 1 : compact JSON with citation metadata (doc_title, version_label, article_no, page, ...)
    body   : original chunk text (what gets embedded / full-text indexed)
    optional "\n===父块===\n" + parent_text (context for the LLM, as in chain.format_context)
"""
import json
import os

META_KEYS = ["doc_title", "doc_no", "version_label", "effective_date", "article_no", "page", "page_end",
             "document_id", "version_id", "chunk_id", "section_title", "section_doc_no", "table_caption",
             "department_name", "visibility"]
PARENT_SEP = "\n===父块===\n"
MAX_CHARS = 1900


def to_segment(row: dict) -> dict:
    m = row["meta"]
    if os.environ.get("SEG_MODE", "body") == "body":
        # 步骤 1：分段只存正文（与原项目向量化内容一致），元信息与父块由网关 /v1/hybrid 按正文回查
        return {"content": (row["text"] or "").strip(), "keywords": []}
    meta = {k: m[k] for k in META_KEYS if m.get(k) not in (None, "", 0) or k == "page"}
    text = (row["text"] or "").strip()
    parent = str(m.get("parent_text") or "").strip()
    content = json.dumps(meta, ensure_ascii=False, separators=(",", ":")) + "\n" + text
    if parent and text not in parent:
        room = MAX_CHARS - len(content) - len(PARENT_SEP)
        if room > 80:  # Dify counts GPT-2 tokens (~1.5-2 per CJK char); keep segments < 4000 tokens
            content += PARENT_SEP + parent[:room]
    keywords = [str(x) for x in (m.get("article_no"), m.get("section_title"), m.get("doc_no")) if x][:5]
    return {"content": content, "keywords": keywords}
