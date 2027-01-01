import re

from langchain_core.documents import Document
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from src.core.config import settings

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

HUMAN_TEMPLATE = "参考资料：\n{context}\n\n用户问题：{question}"

DISCLAIMER = "本回答由系统根据知识库自动生成，仅供参考，具体以正式文件为准。"
REFUSAL = "根据现有知识库无法确定，本问题未找到可核验的制度依据。"
FAST_MODE_RULE = (
    "当前为快速检索模式：若用户问题与校园制度无关（寒暄、问候、致谢、闲聊、"
    "询问你是谁或你能做什么等），不要依据参考资料作答，也不要寒暄，"
    f"直接原样输出：{REFUSAL}"
)


def build_prompt(no_think: bool = False, strict: bool = False) -> ChatPromptTemplate:
    human = HUMAN_TEMPLATE + ("\n/no_think" if no_think else "")
    system = SYSTEM_PROMPT + (FAST_MODE_RULE if strict else "")
    return ChatPromptTemplate.from_messages(
        [
            ("system", system),
            MessagesPlaceholder("history"),
            ("human", human),
        ]
    )


def _citation_label(index: int, metadata: dict) -> str:
    title = str(metadata.get("doc_title") or metadata.get("filename") or "未知文件").strip("《》")
    version = metadata.get("version_label")
    article = metadata.get("article_no")
    page = metadata.get("page")
    parts = [f"[{index}]《{title}》"]
    if version:
        parts.append(f"（{version}）")
    if article:
        parts.append(str(article))
    if page and page != "unknown":
        parts.append(f"第 {page} 页")
    return "，".join(parts)


def format_context(documents: list[Document]) -> str:
    pieces: list[str] = []
    used = 0
    for index, document in enumerate(documents, start=1):
        metadata = document.metadata
        location = _citation_label(index, metadata)
        snippet = document.page_content.strip()
        parent = str(metadata.get("parent_text") or "").strip()
        if parent and snippet not in parent:
            snippet = f"{parent}\n{snippet}"
        block = f"{location}\n{snippet}"
        if used + len(block) > settings.context_max_chars:
            break
        pieces.append(block)
        used += len(block)
    return "\n\n".join(pieces) if pieces else "无可用参考资料"


def build_chain(llm, no_think: bool = False, strict: bool = False) -> object:
    return build_prompt(no_think, strict) | llm | StrOutputParser()


SOURCE_BLOCK_MARKER = "**依据文档**"
_CITATION_INDEX_PATTERN = re.compile(r"\[([0-9][0-9,\s，]*)\]")


def _cited_indices(answer: str) -> set[int]:
    """提取回答中出现的引用编号，例如 [1]、[2,3]。"""
    indices: set[int] = set()
    for group in _CITATION_INDEX_PATTERN.findall(answer or ""):
        for part in re.split(r"[,，\s]+", group):
            if part.isdigit():
                indices.add(int(part))
    return indices


def _source_line(citation: dict) -> str:
    title = str(citation.get("doc_title") or citation.get("filename") or "未知文件").strip("《》")
    doc_no = str(citation.get("doc_no") or "").strip() or "未标注"
    version = str(citation.get("version_label") or "").strip() or "未标注"
    effective = str(citation.get("effective_date") or "").strip() or "未标注"
    return f"《{title}》｜文号：{doc_no}｜版本：{version}｜生效日期：{effective}"


def build_sources_block(citations: list[dict], answer: str = "") -> str:
    """按回答实际引用的文档生成结尾依据块；同一文档只保留一条。"""
    if not citations or SOURCE_BLOCK_MARKER in (answer or ""):
        return ""

    cited = _cited_indices(answer)
    selected = [item for item in citations if item.get("index") in cited] if cited else list(citations)
    if not selected:
        selected = list(citations)

    unique: list[dict] = []
    seen: set[object] = set()
    for citation in selected:
        key = (
            citation.get("document_id")
            or citation.get("filename")
            or citation.get("doc_title")
            or citation.get("index")
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(citation)

    if not unique:
        return ""

    lines = [f"{index}. {_source_line(item)}" for index, item in enumerate(unique, start=1)]
    return "\n\n---\n\n" + SOURCE_BLOCK_MARKER + "\n\n" + "\n".join(lines)


def append_sources_block(answer: str, citations: list[dict]) -> str:
    """把依据块追加到回答末尾；已包含依据块时不重复追加。"""
    block = build_sources_block(citations, answer)
    if not block:
        return answer
    return f"{answer.rstrip()}{block}"


def build_citations(documents: list[Document]) -> list[dict]:
    citations: list[dict] = []
    for index, document in enumerate(documents, start=1):
        metadata = document.metadata
        page = metadata.get("page")
        citations.append(
            {
                "index": index,
                "chunk_id": metadata.get("chunk_id"),
                "document_id": metadata.get("document_id"),
                "version_id": metadata.get("version_id"),
                "source": metadata.get("filename", "未知文件"),
                "filename": metadata.get("filename", "未知文件"),
                "doc_title": metadata.get("doc_title") or metadata.get("filename", "未知文件"),
                "doc_no": metadata.get("doc_no") or None,
                "page": page if isinstance(page, int) else None,
                "page_end": metadata.get("page_end") if isinstance(metadata.get("page_end"), int) else None,
                "article_no": metadata.get("article_no") or None,
                "version_label": metadata.get("version_label") or None,
                "effective_date": metadata.get("effective_date") or None,
                "department": metadata.get("department_name") or None,
                "label": _citation_label(index, metadata),
                "text": document.page_content.strip()[:300],
                "snippet": document.page_content.strip()[:300],
                "preview_url": (
                    f"/api/v1/documents/{metadata.get('document_id')}/preview"
                    if metadata.get("document_id")
                    else None
                ),
            }
        )
    return citations
