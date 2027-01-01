import asyncio
import logging
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import get_current_user, get_owned_conversation
from src.core.config import settings
from src.core.content_filter import screen_text
from src.db.models import Conversation, Message, User
from src.db.session import get_db
from src.schemas.chat import (
    ChatRequest,
    ConversationDetail,
    ConversationOut,
    MessageOut,
    RetrievalDetailOut,
)
from src.services import asr_service
from src.services.agent_service import stream_deep_answer
from src.services.agent_settings import deep_allowed, get_agent_settings
from src.services.cache_service import get_cache_settings
from src.services.chat_service import _sse, prepare_chat, prepare_deep_chat, stream_answer

logger = logging.getLogger(__name__)

router = APIRouter(tags=["问答"])

_AUDIO_SUFFIXES = {".webm", ".ogg", ".wav", ".mp3", ".m4a", ".mp4", ".aac", ".flac"}


@router.post("/chat/asr")
async def chat_asr(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
):
    """把上传的语音转成文字，供前端填入输入框，不直接触发问答。"""
    if not settings.asr_enabled:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="语音转文字未启用")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in _AUDIO_SUFFIXES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="不支持的音频格式")

    limit = settings.asr_max_mb * 1024 * 1024
    size = 0
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as handle:
            tmp_path = Path(handle.name)
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > limit:
                    raise HTTPException(
                        status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"音频不能超过 {settings.asr_max_mb} MB",
                    )
                handle.write(chunk)
        if size == 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="音频为空")

        try:
            text = await asyncio.to_thread(asr_service.transcribe, str(tmp_path))
        except asr_service.AsrUnavailable as exc:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
        except Exception as exc:  # noqa: BLE001
            logger.exception("语音识别失败")
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR, detail="语音识别失败，请稍后重试"
            ) from exc

        if not text:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, detail="没有识别到语音内容，请再说一次"
            )
        return {"text": text}
    finally:
        await file.close()
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


@router.get("/chat/capabilities")
async def chat_capabilities(
    kb_id: int | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    agent_settings = await get_agent_settings(db)
    cache_settings = await get_cache_settings(db)
    deep_enabled = kb_id is not None and deep_allowed(agent_settings, user, kb_id)
    return {
        "deep_enabled": deep_enabled,
        "cache_enabled": bool(cache_settings.get("enabled")),
        "max_rounds": int(agent_settings.get("max_rounds", 3)),
        "role": user.role,
    }


@router.post("/chat/stream")
async def chat_stream(
    payload: ChatRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if payload.app_key == "admin" and user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="无权限访问")
    return StreamingResponse(
        _stream_events(payload, user, db),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


async def _stream_events(payload: ChatRequest, user: User, db: AsyncSession):
    """先推送状态事件，再执行意图识别与检索生成，避免前端长时间空白。"""
    # 内容安全：在检索与生成之前拦截，快速问答和智能问答共用
    result = screen_text(payload.question)
    if result.blocked:
        logger.warning(
            "问答输入被内容安全策略拦截：user=%s category=%s",
            user.id,
            result.category,
        )
        yield _sse("delta", {"content": result.message})
        yield _sse(
            "done",
            {
                "message_id": None,
                "citations": [],
                "disclaimer": "",
                "blocked": True,
            },
        )
        return

    if payload.mode == "deep":
        yield _sse("status", {"stage": "intent", "text": "正在识别意图…"})
    else:
        yield _sse("status", {"stage": "retrieve", "text": "正在检索知识库…"})
    try:
        if payload.mode == "deep":
            context = await prepare_deep_chat(db, user, payload)
            inner = stream_deep_answer(context, user)
        else:
            context = await prepare_chat(db, user, payload)
            inner = stream_answer(context, user)
    except HTTPException as exc:
        yield _sse("error", {"detail": exc.detail})
        yield _sse("done", {"message_id": None, "citations": [], "disclaimer": ""})
        return
    async for chunk in inner:
        yield chunk


@router.get("/conversations", response_model=list[ConversationOut])
async def list_conversations(
    app_key: str | None = Query(default=None, pattern="^(admin|user)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    statement = select(Conversation).where(Conversation.user_id == user.id)
    if app_key:
        statement = statement.where(Conversation.app_key == app_key)
    result = await db.execute(statement.order_by(Conversation.updated_at.desc()).limit(100))
    return result.scalars().all()


@router.post("/conversations", response_model=ConversationOut)
async def create_conversation(
    app_key: str = Query(default="user", pattern="^(admin|user)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if app_key == "admin" and user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="无权限访问")
    conversation = Conversation(user_id=user.id, app_key=app_key, title="新会话")
    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)
    return conversation


@router.patch("/conversations/{conversation_id}", response_model=ConversationOut)
async def rename_conversation(
    conversation_id: int,
    title: str = Query(min_length=1, max_length=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conversation = await get_owned_conversation(db, conversation_id, user)
    conversation.title = title
    await db.commit()
    await db.refresh(conversation)
    return conversation


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conversation = await get_owned_conversation(db, conversation_id, user)
    await db.execute(delete(Message).where(Message.conversation_id == conversation.id))
    await db.delete(conversation)
    await db.commit()
    return {"ok": True}


@router.get("/conversations/{conversation_id}/messages", response_model=ConversationDetail)
async def conversation_messages(
    conversation_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conversation = await get_owned_conversation(db, conversation_id, user)
    result = await db.execute(
        select(Message).where(Message.conversation_id == conversation.id).order_by(Message.id)
    )
    messages = result.scalars().all()
    items = []
    for item in messages:
        out = MessageOut.model_validate(item)
        detail = item.retrieval_detail if isinstance(item.retrieval_detail, dict) else {}
        out.agent_trace = detail.get("agent_trace") or []
        items.append(out)
    return ConversationDetail(
        conversation=ConversationOut.model_validate(conversation),
        messages=items,
    )


@router.get("/messages/{message_id}/retrieval-detail", response_model=RetrievalDetailOut)
async def message_retrieval_detail(
    message_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    message = await db.get(Message, message_id)
    if message is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="消息不存在")
    conversation = await db.get(Conversation, message.conversation_id)
    if conversation is None or conversation.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="消息不存在")
    return RetrievalDetailOut(message_id=message.id, detail=message.retrieval_detail)
