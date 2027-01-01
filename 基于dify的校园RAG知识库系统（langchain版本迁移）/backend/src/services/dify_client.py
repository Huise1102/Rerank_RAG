"""Dify Service API client for campus RAG (Stage C).

Streams fast & deep Chatflow responses from Dify (`/v1/chat-messages`),
normalizes citations to the exact campus-RAG schema, and extracts structured
`decision_trace` steps for the deep-QA frontend panel.
"""
from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx

from src.core.config import settings
from src.generation.chain import DISCLAIMER, REFUSAL, _citation_label

logger = logging.getLogger(__name__)

# 默认知识库 ID -> Dify 下拉选项名映射（可通过 .env 中 DIFY_KB_MAP 覆盖）
DEFAULT_KB_NAME_MAP: dict[int, str] = {
    3: "学生管理规定",
    4: "综合类文件汇编",
}


def parse_dify_kb_map() -> dict[int, dict[str, str]]:
    """解析 .env 中的 DIFY_KB_MAP JSON，返回 {kb_id: {'dataset_id': ..., 'kb_name': ...}}。"""
    raw = (settings.dify_kb_map or "").strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        result: dict[int, dict[str, str]] = {}
        for key, value in parsed.items():
            if str(key).isdigit() and isinstance(value, dict):
                result[int(key)] = {
                    "dataset_id": str(value.get("dataset_id") or ""),
                    "kb_name": str(value.get("kb_name") or ""),
                }
        return result
    except Exception as exc:  # noqa: BLE001
        logger.warning("DIFY_KB_MAP 解析失败，使用默认映射：%s", exc)
        return {}


def resolve_dify_kb_name(kb_id: int, fallback_name: str = "") -> str:
    """将业务知识库 ID 解析为 Dify Chatflow Start 节点的 `kb` 选项值。"""
    kb_map = parse_dify_kb_map()
    if kb_id in kb_map and kb_map[kb_id].get("kb_name"):
        return kb_map[kb_id]["kb_name"]
    if kb_id in DEFAULT_KB_NAME_MAP:
        return DEFAULT_KB_NAME_MAP[kb_id]
    if "学生" in fallback_name:
        return "学生管理规定"
    return "综合类文件汇编"


def resolve_dify_dataset_id(kb_id: int) -> str:
    """根据业务知识库 ID 获取对应的 Dify Dataset ID。"""
    kb_map = parse_dify_kb_map()
    return (kb_map.get(kb_id) or {}).get("dataset_id", "")


def normalize_dify_citations(raw_citations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把 Dify 编排「拼接上下文与引用」节点输出的 citations 转为原系统前端标准结构。"""
    normalized: list[dict[str, Any]] = []
    for pos, item in enumerate(raw_citations or [], start=1):
        idx = int(item.get("index") or pos)
        title = str(item.get("doc_title") or item.get("filename") or "未知文件")
        doc_id = item.get("document_id")
        page = item.get("page")
        meta = {
            "doc_title": title,
            "filename": item.get("filename") or f"{title}.pdf",
            "version_label": item.get("version_label"),
            "article_no": item.get("article_no"),
            "page": page,
        }
        snippet = str(item.get("snippet") or item.get("text") or "")[:300]
        normalized.append(
            {
                "index": idx,
                "chunk_id": item.get("chunk_id"),
                "document_id": doc_id,
                "version_id": item.get("version_id"),
                "source": meta["filename"],
                "filename": meta["filename"],
                "doc_title": title,
                "doc_no": item.get("doc_no") or None,
                "page": page if isinstance(page, int) else None,
                "page_end": item.get("page_end") if isinstance(item.get("page_end"), int) else None,
                "article_no": item.get("article_no") or None,
                "version_label": item.get("version_label") or None,
                "effective_date": item.get("effective_date") or None,
                "department": item.get("department") or None,
                "label": _citation_label(idx, meta),
                "text": snippet,
                "snippet": snippet,
                "preview_url": f"/api/v1/documents/{doc_id}/preview" if doc_id else None,
            }
        )
    return normalized


def strip_dify_footer(answer: str) -> str:
    """移除 Dify 回复末尾附带的免责声明/转人工提示行（原前端已独立展示）。"""
    text = (answer or "").strip()
    for suffix in (
        f"\n\n> {DISCLAIMER}",
        "\n\n> 未找到可核验依据，可点击「转人工」提交问题。",
    ):
        if text.endswith(suffix):
            text = text[: -len(suffix)].rstrip()
    return text


def _select_api_key(mode: str) -> str:
    if mode == "deep":
        return settings.dify_deep_api_key or settings.dify_fast_api_key
    return settings.dify_fast_api_key or settings.dify_deep_api_key


async def stream_dify_chat(
    *,
    base_url: str,
    mode: str,
    kb_name: str,
    query: str,
    user_id: int | str,
    role: str,
    department_id: int | None = None,
    now_iso: str = "",
    dify_conversation_id: str = "",
) -> AsyncIterator[dict[str, Any]]:
    """调用 Dify `/v1/chat-messages` 流式接口，产出标准化事件：

    - {"type": "status", "stage": ..., "text": ...}
    - {"type": "citations", "citations": [...]}
    - {"type": "agent_step", "step": {...}}
    - {"type": "delta", "content": "..."}
    - {"type": "done", "answer": ..., "citations": ..., "trace": ..., "transfer_required": bool, "dify_conversation_id": ...}
    - {"type": "error", "detail": "..."}
    """
    api_key = _select_api_key(mode)
    if not api_key:
        yield {"type": "error", "detail": "尚未配置 DIFY_FAST_API_KEY / DIFY_DEEP_API_KEY"}
        return

    url = f"{base_url.rstrip('/')}/v1/chat-messages"
    payload = {
        "inputs": {
            "kb": kb_name,
            "role": role or "student",
            "department_id": str(department_id) if department_id is not None else "",
            "now": now_iso or "",
        },
        "query": query,
        "response_mode": "streaming",
        "conversation_id": dify_conversation_id or "",
        "user": f"campus-user-{user_id}",
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    citations: list[dict[str, Any]] = []
    trace: list[dict[str, Any]] = []
    parts: list[str] = []
    transfer_required = False
    conv_id = dify_conversation_id or ""

    yield {"type": "status", "stage": "retrieve", "text": "正在通过 Dify 编排检索与生成…"}

    timeout = httpx.Timeout(float(settings.dify_timeout_seconds), connect=15.0)
    try:
        async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
            async with client.stream("POST", url, headers=headers, json=payload) as resp:
                if resp.status_code >= 400:
                    body = (await resp.aread()).decode("utf-8", errors="replace")[:300]
                    yield {"type": "error", "detail": f"Dify 接口返回 {resp.status_code}：{body}"}
                    return

                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    try:
                        event = json.loads(line[5:].strip())
                    except json.JSONDecodeError:
                        continue
                    if event.get("conversation_id"):
                        conv_id = str(event["conversation_id"])

                    ev_type = event.get("event")
                    if ev_type == "node_finished":
                        data = event.get("data") or {}
                        title = str(data.get("title") or "")
                        outputs = data.get("outputs") or {}
                        if data.get("status") == "failed":
                            yield {"type": "error", "detail": f"Dify 节点 {title} 失败：{data.get('error')}"}
                            return
                        if title == "拼接上下文与引用" and outputs.get("citations"):
                            try:
                                raw_cites = json.loads(outputs["citations"])
                                citations = normalize_dify_citations(raw_cites)
                                yield {"type": "citations", "citations": citations}
                            except Exception:  # noqa: BLE001
                                pass
                        if outputs.get("transfer_required") == "yes":
                            transfer_required = True
                        if outputs.get("decision_trace"):
                            try:
                                parsed_trace = json.loads(outputs["decision_trace"])
                                if isinstance(parsed_trace, list):
                                    trace = parsed_trace
                                    for step in trace:
                                        yield {"type": "agent_step", "step": step}
                            except Exception:  # noqa: BLE001
                                pass
                    elif ev_type == "message":
                        chunk = str(event.get("answer") or "")
                        if chunk:
                            parts.append(chunk)
                            yield {"type": "delta", "content": chunk}
                    elif ev_type == "error":
                        yield {"type": "error", "detail": str(event.get("message") or "Dify 执行出错")}
                        return
    except Exception as exc:  # noqa: BLE001
        logger.warning("Dify 流式调用异常：%s", exc)
        yield {"type": "error", "detail": f"Dify 服务连接异常：{exc}"}
        return

    answer = "".join(parts).strip() or REFUSAL
    if answer.startswith(REFUSAL):
        transfer_required = True
    yield {
        "type": "done",
        "answer": answer,
        "citations": citations,
        "trace": trace,
        "transfer_required": transfer_required,
        "dify_conversation_id": conv_id,
    }
