import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass
from typing import AsyncIterator

from fastapi import HTTPException, status
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.db.models import (
    Conversation,
    Department,
    KnowledgeBase,
    Message,
    RetrievalLog,
    StrategyPreset,
    User,
    utcnow,
)
from src.db.session import async_session_factory
from src.generation.chain import (
    DISCLAIMER,
    REFUSAL,
    append_sources_block,
    build_chain,
    build_citations,
    build_sources_block,
    format_context,
)
from src.generation.llm import active_model_name, build_chat_model, llm_available
from src.retrieval.rerank import MetadataBoostReranker
from src.retrieval.retrievers import build_retriever, get_cross_encoder
from src.retrieval.scope import RetrievalScope
from src.schemas.chat import ChatRequest
from src.services.agent_settings import deep_allowed, get_agent_settings
from src.services.cache_service import lookup_cached_answer, store_cached_answer
from src.services.kb_service import can_access_kb
from src.services.dify_client import (
    resolve_dify_kb_name,
    stream_dify_chat,
    strip_dify_footer,
)
from src.services.setting_service import get_model_config

logger = logging.getLogger(__name__)


@dataclass
class ChatContext:
    conversation_id: int
    user_message_id: int
    kb: KnowledgeBase
    strategy: StrategyPreset | None
    strategy_name: str
    documents: list
    citations: list[dict]
    detail: dict
    history: list[BaseMessage]
    question: str
    model_config: dict
    scope: RetrievalScope
    transfer_required: bool = False
    cached_answer: str | None = None
    cache_eligible: bool = False
    agent_config: dict | None = None
    prev_intent: str | None = None
    rewritten_question: str | None = None


def _sse(event: str, data: dict) -> str:
    payload = {"event": event, **data}
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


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
REWRITE_MARKERS = (
    "这个",
    "那个",
    "它",
    "上述",
    "前面",
    "刚才",
    "上面",
    "第三点",
    "第二条",
    "呢",
    "详细",
    "展开",
    "说说",
    "继续",
    "再说",
)


def _needs_rewrite(question: str) -> bool:
    """判断问题是否含指代或省略，需要结合上下文改写。"""
    text = re.sub(r"\s+", "", question or "")
    if not text:
        return False
    if len(text) <= 8:
        return True
    return any(marker in text for marker in REWRITE_MARKERS)


async def _rewrite_question(
    model_config: dict, history: list[BaseMessage], question: str
) -> str:
    """把省略式追问改写为自包含问题，失败时回退原文。"""
    if not history or not _needs_rewrite(question):
        return question
    suffix = "\n/no_think" if active_model_name(model_config).lower().startswith("qwen3") else ""
    messages: list[BaseMessage] = [SystemMessage(content=REWRITE_SYSTEM_PROMPT)]
    for item in history[-4:]:
        content = str(getattr(item, "content", "") or "")[:300]
        if content:
            messages.append(type(item)(content=content))
    messages.append(HumanMessage(content=question + suffix))
    try:
        model = build_chat_model(model_config, streaming=False)
        bound = (
            model.bind(max_tokens=64, temperature=0)
            if hasattr(model, "bind")
            else model
        )
        response = await asyncio.wait_for(bound.ainvoke(messages), timeout=10)
        text = re.sub(r"<think>.*?</think>", "", str(response.content or ""), flags=re.S | re.I)
        text = text.strip().strip('"“”').strip()
        return text[:200] if text else question
    except Exception as exc:  # noqa: BLE001 —— 改写失败不应阻断问答
        logger.warning("问题改写失败，使用原文：%s", exc)
        return question


async def _resolve_strategy(db: AsyncSession, strategy_id: int | None, is_admin: bool) -> StrategyPreset | None:
    if strategy_id is not None:
        preset = await db.get(StrategyPreset, strategy_id)
        if preset is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="策略不存在")
        if not is_admin and not preset.is_open:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="该策略未开放")
        return preset
    result = await db.execute(
        select(StrategyPreset).where(StrategyPreset.is_default.is_(True)).limit(1)
    )
    preset = result.scalar_one_or_none()
    if preset is None:
        result = await db.execute(
            select(StrategyPreset).where(StrategyPreset.is_open.is_(True)).order_by(StrategyPreset.id).limit(1)
        )
        preset = result.scalar_one_or_none()
    if preset and not is_admin and not preset.is_open:
        return None
    return preset


async def _load_history(db: AsyncSession, conversation_id: int, exclude_message_id: int) -> list[BaseMessage]:
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id, Message.id != exclude_message_id)
        .order_by(Message.id.desc())
        .limit(settings.history_max_turns * 2)
    )
    messages = list(reversed(result.scalars().all()))
    history: list[BaseMessage] = []
    for item in messages:
        if item.role == "user":
            history.append(HumanMessage(content=item.content))
        elif item.role == "assistant":
            history.append(AIMessage(content=item.content))
    return history


async def _resolve_chat_kb(db: AsyncSession, kb_id: int, user: User) -> KnowledgeBase:
    kb = await db.get(KnowledgeBase, kb_id)
    if kb is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="知识库不存在或未发布")
    user_department = await db.get(Department, user.department_id) if user.department_id else None
    if not can_access_kb(
        user.role,
        user.department_id,
        kb.visibility,
        kb.department_id,
        kb.department_ids,
        kb.status,
        user_department.status if user_department else None,
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="知识库不存在或未发布")
    return kb


async def _resolve_visible_kbs(db: AsyncSession, user: User) -> list[KnowledgeBase]:
    """按用户角色和部门解析全部可问答的已发布知识库。"""
    result = await db.execute(
        select(KnowledgeBase)
        .where(KnowledgeBase.status == "published")
        .order_by(KnowledgeBase.id)
    )
    candidates = list(result.scalars().all())
    user_department = await db.get(Department, user.department_id) if user.department_id else None
    department_status = user_department.status if user_department else None
    return [
        kb
        for kb in candidates
        if can_access_kb(
            user.role,
            user.department_id,
            kb.visibility,
            kb.department_id,
            kb.department_ids,
            kb.status,
            department_status,
        )
    ]


async def _retrieve_multi_kb(
    kbs: list[KnowledgeBase],
    preset: StrategyPreset | None,
    scope: RetrievalScope,
    question: str,
) -> tuple[list, int, int, bool, dict, dict]:
    """对多个知识库并行检索，合并去重后统一精排。"""
    bundles: list[tuple[KnowledgeBase, object]] = []
    for kb in kbs:
        try:
            bundle = build_retriever(
                kb.id,
                preset,
                scope,
                rerank_override=False,
                vector_top_k_override=20,
                bm25_top_k_override=20,
            )
        except ValueError as exc:
            logger.warning("知识库 %s 暂不可检索：%s", kb.id, exc)
            continue
        bundles.append((kb, bundle))

    if not bundles:
        return [], 0, 0, False, {}, {}

    outcomes = await asyncio.gather(
        *(bundle.retriever.ainvoke(question) for _, bundle in bundles),
        return_exceptions=True,
    )
    merged = []
    seen: set[str] = set()
    vector_hits = 0
    bm25_hits = 0
    fields: dict = {}
    hit_counts: dict[int, int] = {}
    per_kb_limit = max(5, 60 // len(bundles))

    for (kb, bundle), outcome in zip(bundles, outcomes):
        if isinstance(outcome, Exception):
            logger.warning("知识库 %s 检索失败：%s", kb.id, outcome)
            continue
        vector_hits += len(bundle.vector_tracker.bucket) if bundle.vector_tracker else 0
        bm25_hits += len(bundle.bm25_tracker.bucket) if bundle.bm25_tracker else 0
        hit_counts[kb.id] = len(outcome)
        if not fields:
            fields = dict(bundle.fields)
        for doc in list(outcome)[:per_kb_limit]:
            meta = doc.metadata or {}
            key = str(
                meta.get("chunk_id")
                or (
                    f"{meta.get('kb_id')}:{meta.get('document_id')}:"
                    f"{meta.get('page')}:{doc.page_content[:80]}"
                )
            )
            if key in seen:
                continue
            seen.add(key)
            merged.append(doc)

    if not merged:
        return [], vector_hits, bm25_hits, False, fields, hit_counts

    use_rerank = preset.rerank if preset else settings.rerank_enabled
    top_n = preset.rerank_top_n if preset else settings.rerank_top_n
    fields = {**fields, "multi_kb": True, "per_kb_limit": per_kb_limit}
    if use_rerank:
        reranker = MetadataBoostReranker(model=get_cross_encoder(), top_n=top_n)
        ranked = await asyncio.to_thread(reranker.compress_documents, merged, question)
        return list(ranked), vector_hits, bm25_hits, True, fields, hit_counts
    return merged[:top_n], vector_hits, bm25_hits, False, fields, hit_counts


async def prepare_chat(db: AsyncSession, user: User, payload: ChatRequest) -> ChatContext:
    is_admin = user.role == "admin"
    model_config = await get_model_config(db)
    if not llm_available(model_config):
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="尚未配置大模型密钥，请在项目根 .env 中设置 LLM_API_KEY",
        )

    auto_mode = payload.kb_id is None
    if auto_mode:
        visible_kbs = await _resolve_visible_kbs(db, user)
        if not visible_kbs:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="暂无可访问的知识库")
        kb = visible_kbs[0]
    else:
        kb = await _resolve_chat_kb(db, payload.kb_id, user)
        visible_kbs = [kb]
    kb_ids = [item.id for item in visible_kbs]

    preset = await _resolve_strategy(db, payload.strategy_id, is_admin)
    scope = RetrievalScope.from_user(user)
    strategy_id = preset.id if preset else None
    cache_eligible = payload.mode == "fast" and not auto_mode
    if cache_eligible and payload.conversation_id is not None:
        existing_messages = await db.scalar(
            select(func.count(Message.id)).where(
                Message.conversation_id == payload.conversation_id
            )
        )
        cache_eligible = int(existing_messages or 0) == 0
    cached = None
    if cache_eligible:
        cached = await lookup_cached_answer(db, kb, strategy_id, scope, payload.question)

    if payload.conversation_id is not None:
        conversation = await db.get(Conversation, payload.conversation_id)
        if conversation is None or conversation.user_id != user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="会话不存在")
        conversation.kb_id = None if auto_mode else kb.id
    else:
        title = payload.question.strip()[:30] or "新会话"
        conversation = Conversation(
            user_id=user.id,
            kb_id=None if auto_mode else kb.id,
            app_key=payload.app_key,
            title=title,
        )
        db.add(conversation)
        await db.flush()

    user_message = Message(
        conversation_id=conversation.id,
        role="user",
        content=payload.question,
        kb_id=kb.id,
        strategy_id=strategy_id,
    )
    db.add(user_message)
    await db.commit()
    await db.refresh(user_message)
    await db.refresh(conversation)

    history = await _load_history(db, conversation.id, user_message.id)
    rewritten_question = await _rewrite_question(model_config, history, payload.question)
    if cached is not None:
        cached_detail = dict(cached.get("detail") or {})
        cached_detail["cache"] = {
            "hit": True,
            "epoch": kb.index_epoch,
            "created_at": cached.get("created_at", ""),
            "match_type": cached.get("match_type", "exact"),
            "similarity": cached.get("similarity"),
            "matched_question": cached.get("matched_question", ""),
        }
        cached_detail["strategy"] = cached.get("strategy_name") or cached_detail.get("strategy", "")
        return ChatContext(
            conversation_id=conversation.id,
            user_message_id=user_message.id,
            kb=kb,
            strategy=preset,
            strategy_name=cached.get("strategy_name") or (preset.name if preset else "系统默认"),
            documents=[],
            citations=cached.get("citations") or [],
            detail=cached_detail,
            history=history,
            question=payload.question,
            model_config=model_config,
            scope=scope,
            transfer_required=False,
            cached_answer=cached.get("answer", ""),
            cache_eligible=True,
        )

    if model_config.get("provider") == "dify":
        return ChatContext(
            conversation_id=conversation.id,
            user_message_id=user_message.id,
            kb=kb,
            strategy=preset,
            strategy_name="Dify 固定编排",
            documents=[],
            citations=[],
            detail={
                "strategy": "Dify 固定编排",
                "engine": "dify",
                "rerank": True,
                "role": scope.role,
                "department_id": scope.department_id,
                "visibility_scope": scope.description,
                "kb_ids": kb_ids,
                "cache": {"hit": False, "epoch": kb.index_epoch, "multi_kb": False},
            },
            history=history,
            question=payload.question,
            model_config=model_config,
            scope=scope,
            transfer_required=False,
            cache_eligible=cache_eligible,
        )

    started = time.perf_counter()
    if auto_mode:
        documents, vector_hits, bm25_hits, used_rerank, fields, hit_counts = (
            await _retrieve_multi_kb(visible_kbs, preset, scope, rewritten_question)
        )
    else:
        bundle = build_retriever(kb.id, preset, scope)
        try:
            documents = await bundle.retriever.ainvoke(rewritten_question)
        except ValueError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, detail=str(exc))
        vector_hits = len(bundle.vector_tracker.bucket) if bundle.vector_tracker else 0
        bm25_hits = len(bundle.bm25_tracker.bucket) if bundle.bm25_tracker else 0
        used_rerank = bundle.used_rerank
        fields = bundle.fields
        hit_counts = {kb.id: len(documents)}
    duration_ms = int((time.perf_counter() - started) * 1000)

    citations = build_citations(documents)
    versions = sorted(
        {
            f"{item.metadata.get('document_id')}:{item.metadata.get('version_label')}"
            for item in documents
            if item.metadata.get("document_id")
        }
    )
    detail = {
        "strategy": preset.name if preset else "系统默认",
        "rerank": used_rerank,
        "vector_hits": vector_hits,
        "bm25_hits": bm25_hits,
        "fused_hits": max(vector_hits, bm25_hits),
        "reranked_hits": len(documents),
        "duration_ms": duration_ms,
        "role": scope.role,
        "department_id": scope.department_id,
        "visibility_scope": scope.description,
        "versions": versions,
        "params": fields,
        "kb_ids": kb_ids,
        "kb_hit_counts": hit_counts,
        "auto_scope": auto_mode,
        "cache": {
            "hit": False,
            "epoch": max(item.index_epoch for item in visible_kbs),
            "multi_kb": auto_mode,
        },
        "documents": [
            {
                "index": index,
                "filename": item.metadata.get("filename", ""),
                "page": item.metadata.get("page"),
                "article_no": item.metadata.get("article_no"),
                "version_label": item.metadata.get("version_label"),
                "document_id": item.metadata.get("document_id"),
                "kb_id": item.metadata.get("kb_id"),
                "preview": item.page_content.strip()[:160],
            }
            for index, item in enumerate(documents, start=1)
        ],
    }

    return ChatContext(
        conversation_id=conversation.id,
        user_message_id=user_message.id,
        kb=kb,
        strategy=preset,
        strategy_name=preset.name if preset else "系统默认",
        documents=documents,
        citations=citations,
        detail=detail,
        history=history,
        question=rewritten_question,
        model_config=model_config,
        scope=scope,
        transfer_required=not citations,
        cache_eligible=cache_eligible,
    )


async def prepare_deep_chat(db: AsyncSession, user: User, payload: ChatRequest) -> ChatContext:
    """准备智能问答上下文，检索交给 Agent 循环执行。"""
    if payload.kb_id is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail="智能问答需要先选择知识库"
        )
    agent_settings = await get_agent_settings(db)
    kb = await _resolve_chat_kb(db, payload.kb_id, user)
    if not deep_allowed(agent_settings, user, kb.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="当前知识库未开放智能问答")
    model_config = await get_model_config(db)
    if not llm_available(model_config):
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="尚未配置大模型密钥，请在项目根 .env 中设置 LLM_API_KEY",
        )

    is_admin = user.role == "admin"
    preset = await _resolve_strategy(db, payload.strategy_id, is_admin)
    scope = RetrievalScope.from_user(user)

    if payload.conversation_id is not None:
        conversation = await db.get(Conversation, payload.conversation_id)
        if conversation is None or conversation.user_id != user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="会话不存在")
        conversation.kb_id = kb.id
    else:
        title = payload.question.strip()[:30] or "新会话"
        conversation = Conversation(
            user_id=user.id, kb_id=kb.id, app_key=payload.app_key, title=title
        )
        db.add(conversation)
        await db.flush()

    user_message = Message(
        conversation_id=conversation.id,
        role="user",
        content=payload.question,
        kb_id=kb.id,
        strategy_id=preset.id if preset else None,
    )
    db.add(user_message)
    await db.commit()
    await db.refresh(user_message)
    await db.refresh(conversation)
    history = await _load_history(db, conversation.id, user_message.id)
    prev_result = await db.execute(
        select(Message)
        .where(
            Message.conversation_id == conversation.id,
            Message.role == "assistant",
            Message.id < user_message.id,
        )
        .order_by(Message.id.desc())
        .limit(1)
    )
    prev_message = prev_result.scalar_one_or_none()
    prev_intent = None
    if prev_message and isinstance(prev_message.retrieval_detail, dict):
        prev_intent = prev_message.retrieval_detail.get("agent_intent")
    rewritten_question = await _rewrite_question(model_config, history, payload.question)

    detail = {
        "strategy": preset.name if preset else "系统默认",
        "mode": "deep",
        "rewritten_question": rewritten_question,
        "rerank": bool(preset.rerank) if preset else settings.rerank_enabled,
        "vector_hits": 0,
        "bm25_hits": 0,
        "fused_hits": 0,
        "reranked_hits": 0,
        "duration_ms": 0,
        "role": scope.role,
        "department_id": scope.department_id,
        "visibility_scope": scope.description,
        "versions": [],
        "cache": {"hit": False, "epoch": kb.index_epoch},
        "agent_trace": [],
        "agent_rounds": 0,
        "agent_retrievals": 0,
        "documents": [],
    }
    return ChatContext(
        conversation_id=conversation.id,
        user_message_id=user_message.id,
        kb=kb,
        strategy=preset,
        strategy_name=preset.name if preset else "系统默认",
        documents=[],
        citations=[],
        detail=detail,
        history=history,
        question=payload.question,
        model_config=model_config,
        scope=scope,
        transfer_required=False,
        cache_eligible=False,
        agent_config=agent_settings,
        prev_intent=prev_intent,
        rewritten_question=rewritten_question,
    )


async def _persist_answer(
    context: ChatContext, user_id: int, answer: str, failed: str | None
) -> int | None:
    async with async_session_factory() as db:
        message = Message(
            conversation_id=context.conversation_id,
            role="assistant",
            content=answer,
            kb_id=context.kb.id,
            strategy_id=context.strategy.id if context.strategy else None,
            citations=context.citations,
            retrieval_detail=context.detail,
        )
        db.add(message)
        await db.flush()
        conversation = await db.get(Conversation, context.conversation_id)
        if conversation is not None:
            conversation.updated_at = utcnow()
        db.add(
            RetrievalLog(
                user_id=user_id,
                kb_id=context.kb.id,
                conversation_id=context.conversation_id,
                message_id=message.id,
                strategy_id=context.strategy.id if context.strategy else None,
                strategy_name=context.strategy_name,
                role=context.scope.role,
                department_id=context.scope.department_id,
                visibility_scope=context.scope.description,
                document_versions=context.detail.get("versions", []),
                question=context.question[:500],
                vector_hits=context.detail.get("vector_hits", 0),
                bm25_hits=context.detail.get("bm25_hits", 0),
                fused_hits=context.detail.get("fused_hits", 0),
                reranked_hits=context.detail.get("reranked_hits", 0),
                duration_ms=context.detail.get("duration_ms", 0),
                cache_hit=bool(context.detail.get("cache", {}).get("hit", False)),
                citations=context.citations,
            )
        )
        await db.commit()
        await db.refresh(message)
        if failed:
            logger.warning("回答生成中断：%s", failed)
        return message.id


async def stream_answer(context: ChatContext, user: User) -> AsyncIterator[str]:
    yield _sse(
        "meta",
        {
            "conversation_id": context.conversation_id,
            "user_message_id": context.user_message_id,
            "strategy": context.strategy_name,
            "transfer_required": context.transfer_required,
        },
    )
    yield _sse("citations", {"citations": context.citations})

    if context.cached_answer is not None:
        answer = append_sources_block(context.cached_answer, context.citations)
        for index in range(0, len(answer), 48):
            yield _sse("delta", {"content": answer[index : index + 48]})
            await asyncio.sleep(0.02)
        message_id = await _persist_answer(context, user.id, answer, None)
        yield _sse(
            "done",
            {
                "message_id": message_id,
                "citations": context.citations,
                "disclaimer": DISCLAIMER,
                "transfer_required": False,
                "cached": True,
                "cache_created_at": context.detail.get("cache", {}).get("created_at", ""),
            },
        )
        return

    if context.model_config.get("provider") == "dify":
        started = time.perf_counter()
        base_url = str(context.model_config.get("dify_base_url") or settings.dify_base_url)
        kb_name = resolve_dify_kb_name(context.kb.id, context.kb.name)
        answer = REFUSAL
        failure: str | None = None
        transfer_required = False
        async for ev in stream_dify_chat(
            base_url=base_url,
            mode="fast",
            kb_name=kb_name,
            query=context.question,
            user_id=user.id,
            role=context.scope.role,
            department_id=context.scope.department_id,
            now_iso=context.scope.now_iso,
        ):
            et = ev.get("type")
            if et == "status":
                yield _sse("status", {"stage": ev.get("stage", "retrieve"), "text": ev.get("text", "")})
            elif et == "citations":
                context.citations = ev.get("citations") or []
                yield _sse("citations", {"citations": context.citations})
            elif et == "delta":
                yield _sse("delta", {"content": ev.get("content", "")})
            elif et == "error":
                failure = str(ev.get("detail") or "Dify 调用失败")
                yield _sse("error", {"detail": failure})
            elif et == "done":
                answer = strip_dify_footer(ev.get("answer") or REFUSAL)
                context.citations = ev.get("citations") or context.citations
                transfer_required = bool(ev.get("transfer_required"))

        refused = answer.startswith(REFUSAL)
        if refused and context.citations:
            yield _sse("citations", {"citations": []})
        context.detail.update(
            {
                "duration_ms": int((time.perf_counter() - started) * 1000),
                "reranked_hits": len(context.citations),
                "versions": sorted(
                    {
                        f"{c.get('document_id')}:{c.get('version_label')}"
                        for c in context.citations
                        if c.get("document_id")
                    }
                ),
            }
        )
        message_id = await _persist_answer(context, user.id, answer, failure)
        if context.cache_eligible and failure is None and not transfer_required and not refused:
            cache_detail = dict(context.detail)
            cache_detail["transfer_required"] = False
            await store_cached_answer(
                context.kb.id,
                context.kb.index_epoch,
                context.strategy.id if context.strategy else None,
                context.strategy_name,
                context.scope,
                context.question,
                answer,
                context.citations,
                cache_detail,
            )
        yield _sse(
            "done",
            {
                "message_id": message_id,
                "citations": [] if refused else context.citations,
                "disclaimer": DISCLAIMER,
                "transfer_required": transfer_required,
                "cached": False,
            },
        )
        return

    if not context.documents:
        message_id = await _persist_answer(context, user.id, REFUSAL, None)
        yield _sse("delta", {"content": REFUSAL})
        yield _sse(
            "done",
            {
                "message_id": message_id,
                "citations": context.citations,
                "disclaimer": DISCLAIMER,
                "transfer_required": True,
            },
        )
        return

    config = context.model_config
    no_think = active_model_name(config).lower().startswith("qwen3")
    chain = build_chain(build_chat_model(config), no_think=no_think, strict=True)
    yield _sse("status", {"stage": "generate", "text": "正在生成回答…"})
    parts: list[str] = []
    failure: str | None = None
    try:
        async for chunk in chain.astream(
            {
                "context": format_context(context.documents),
                "question": context.question,
                "history": context.history,
            }
        ):
            text = str(chunk)
            if not text:
                continue
            parts.append(text)
            yield _sse("delta", {"content": text})
    except Exception as exc:
        failure = str(exc)
        yield _sse("error", {"detail": "回答生成失败，请稍后重试"})

    answer = "".join(parts).strip()
    transfer_required = context.transfer_required
    visible = re.sub(r"<think>.*?</think>", "", answer, flags=re.S | re.I).strip()
    if not visible:
        answer = REFUSAL
        visible = REFUSAL
        transfer_required = True
    refused = visible.startswith(REFUSAL)
    if refused and context.citations:
        yield _sse("citations", {"citations": []})
    if not refused and context.citations:
        block = build_sources_block(context.citations, visible)
        if block:
            yield _sse("delta", {"content": block})
            answer = f"{answer.rstrip()}{block}"
            visible = f"{visible.rstrip()}{block}"
    message_id = await _persist_answer(context, user.id, answer, failure)
    if (
        context.cache_eligible
        and failure is None
        and not transfer_required
        and not refused
    ):
        cache_detail = dict(context.detail)
        cache_detail["transfer_required"] = False
        await store_cached_answer(
            context.kb.id,
            context.kb.index_epoch,
            context.strategy.id if context.strategy else None,
            context.strategy_name,
            context.scope,
            context.question,
            answer,
            context.citations,
            cache_detail,
        )
    yield _sse(
        "done",
        {
            "message_id": message_id,
            "citations": [] if refused else context.citations,
            "disclaimer": DISCLAIMER,
            "transfer_required": transfer_required,
            "cached": False,
        },
    )
