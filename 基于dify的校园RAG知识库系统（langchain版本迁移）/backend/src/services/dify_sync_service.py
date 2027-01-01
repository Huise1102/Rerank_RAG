"""Dify Knowledge Base & Gateway BM25 lifecycle sync service (Stage C3).

Hooks into document_service (publish / rollback / repeal / archive / remove):
- Reads the parsed clause chunks for the published version from local BM25 index
- Deletes any previous Dify document matching `<doc_title>.txt`
- Uploads the body-only segments separated by `#####SEG#####` via Dify Dataset Service API
- Triggers gateway `POST /v1/bm25/reload` so BM25 + ACL metadata stay in sync
"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from src.core.config import settings
from src.retrieval import bm25
from src.services.dify_client import resolve_dify_dataset_id

logger = logging.getLogger(__name__)
SEGMENT_SEPARATOR = "\n\n#####SEG#####\n\n"


def _dify_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.dify_dataset_api_key}",
        "Content-Type": "application/json",
    }


async def reload_gateway_bm25(kb_id: int | None = None) -> bool:
    """通知模型网关刷新指定知识库的 BM25 索引缓存。"""
    gw = (settings.dify_gateway_url or "").strip().rstrip("/")
    key = (settings.dify_gateway_key or "").strip()
    if not gw or not key:
        return False
    url = f"{gw}/v1/bm25/reload" + (f"?kb={kb_id}" if kb_id is not None else "")
    try:
        async with httpx.AsyncClient(timeout=15.0, trust_env=False) as client:
            resp = await client.post(url, headers={"Authorization": f"Bearer {key}"})
            resp.raise_for_status()
            return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("通知网关刷新 BM25 失败（kb=%s）：%s", kb_id, exc)
        return False


async def _delete_dify_docs_by_name(dataset_id: str, doc_name: str) -> int:
    """删除 Dify 知识库中同名文档（用于版本覆盖、废止、归档、删除）。"""
    base = settings.dify_base_url.rstrip("/")
    deleted = 0
    async with httpx.AsyncClient(timeout=30.0, trust_env=False) as client:
        resp = await client.get(
            f"{base}/v1/datasets/{dataset_id}/documents",
            headers=_dify_headers(),
            params={"keyword": doc_name, "limit": 100},
        )
        resp.raise_for_status()
        for item in resp.json().get("data") or []:
            if item.get("name") in (doc_name, f"{doc_name}.txt"):
                del_resp = await client.delete(
                    f"{base}/v1/datasets/{dataset_id}/documents/{item['id']}",
                    headers=_dify_headers(),
                )
                if del_resp.status_code < 400:
                    deleted += 1
    return deleted


def _extract_version_texts(kb_id: int, document_id: int, version_id: int) -> list[str]:
    """从本地 BM25 持久化块中提取指定版本的正文块（按原顺序）。"""
    docs = bm25.load_documents(kb_id)
    matched = [
        d
        for d in docs
        if d.metadata.get("document_id") == document_id
        and d.metadata.get("version_id") == version_id
    ]
    matched.sort(key=lambda d: int(d.metadata.get("chunk_index") or 0))
    return [(d.page_content or "").strip() for d in matched if (d.page_content or "").strip()]


async def sync_document_published(document: Any, version: Any) -> dict[str, Any]:
    """文档版本发布或回滚后，把该版本的条款块同步写入 Dify 知识库。"""
    dataset_id = resolve_dify_dataset_id(document.kb_id)
    if not settings.dify_dataset_api_key or not dataset_id:
        return {"synced": False, "reason": "not_configured"}

    texts = _extract_version_texts(document.kb_id, document.id, version.id)
    if not texts:
        return {"synced": False, "reason": "no_chunks"}

    base = settings.dify_base_url.rstrip("/")
    doc_name = f"{document.title}.txt"
    try:
        removed = await _delete_dify_docs_by_name(dataset_id, document.title)
        payload = {
            "name": doc_name,
            "text": SEGMENT_SEPARATOR.join(texts),
            "indexing_technique": "high_quality",
            "doc_form": "text_model",
            "doc_language": "Chinese Simplified",
            "process_rule": {
                "mode": "custom",
                "rules": {
                    "pre_processing_rules": [
                        {"id": "remove_extra_spaces", "enabled": False},
                        {"id": "remove_urls_emails", "enabled": False},
                    ],
                    "segmentation": {
                        "separator": SEGMENT_SEPARATOR.strip("\n"),
                        "max_tokens": 4000,
                        "chunk_overlap": 0,
                    },
                },
            },
        }
        async with httpx.AsyncClient(timeout=120.0, trust_env=False) as client:
            resp = await client.post(
                f"{base}/v1/datasets/{dataset_id}/document/create-by-text",
                headers=_dify_headers(),
                json=payload,
            )
            resp.raise_for_status()
            dify_doc_id = (resp.json().get("document") or {}).get("id", "")
        reloaded = await reload_gateway_bm25(document.kb_id)
        logger.info(
            "Dify 同步发布成功：kb=%s doc=%s version=%s segments=%s dify_doc=%s",
            document.kb_id,
            document.id,
            version.version_label,
            len(texts),
            dify_doc_id,
        )
        return {
            "synced": True,
            "dify_document_id": dify_doc_id,
            "segments": len(texts),
            "replaced": removed,
            "gateway_reloaded": reloaded,
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning("Dify 同步发布失败（kb=%s doc=%s）：%s", document.kb_id, document.id, exc)
        return {"synced": False, "reason": str(exc)[:200]}


async def sync_document_removed(kb_id: int, title: str, document_id: int) -> dict[str, Any]:
    """文档废止、归档或删除后，从 Dify 知识库移除对应文档并刷新网关 BM25。"""
    dataset_id = resolve_dify_dataset_id(kb_id)
    if not settings.dify_dataset_api_key or not dataset_id:
        return {"synced": False, "reason": "not_configured"}
    try:
        removed = await _delete_dify_docs_by_name(dataset_id, title)
        reloaded = await reload_gateway_bm25(kb_id)
        logger.info("Dify 同步移除完成：kb=%s doc=%s removed=%s", kb_id, document_id, removed)
        return {"synced": True, "removed": removed, "gateway_reloaded": reloaded}
    except Exception as exc:  # noqa: BLE001
        logger.warning("Dify 同步移除失败（kb=%s doc=%s）：%s", kb_id, document_id, exc)
        return {"synced": False, "reason": str(exc)[:200]}
