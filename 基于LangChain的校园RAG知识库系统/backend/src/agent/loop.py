import asyncio
import json
import logging
import re
import time
from collections.abc import AsyncIterator

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from src.agent.prompts import (
    AGENT_SYSTEM_PROMPT,
    EVIDENCE_CHECK_PROMPT,
    FORCE_ANSWER_PROMPT,
    INTENT_SYSTEM_PROMPT,
    RETRIEVE_FIRST_PROMPT,
    intent_instruction,
)
from src.agent.state import AgentState
from src.agent.tools import TOOL_SCHEMAS, chunk_identity, retrieve_documents
from src.db.models import StrategyPreset
from src.generation.chain import REFUSAL, _citation_label

MAX_EVIDENCE = 12
DEFAULT_STRATEGY = "hybrid_rerank"
INTENT_HISTORY_MESSAGES = 4
INTENT_TIMEOUT_SECONDS = 15
INTENT_MAX_TOKENS = 32
FOLLOWUP_PREFIXES = (
    "详细",
    "展开",
    "说说",
    "讲讲",
    "继续",
    "接着",
    "然后",
    "为什么",
    "为啥",
    "再说",
    "多讲",
)

logger = logging.getLogger(__name__)


def _no_think_suffix(model) -> str:
    """qwen3 系列模型追加 /no_think 关闭思考链，避免思考内容占满输出预算。"""
    name = str(getattr(model, "model_name", "") or "").lower()
    return "\n/no_think" if name.startswith("qwen3") else ""


def _format_evidence(state: AgentState, documents: list) -> str:
    if not documents:
        return "未检索到新的可核验依据。可以换用更具体的关键词，或改用其他检索策略。"
    lines = ["检索到以下证据，编号可在回答中直接引用："]
    for document in documents:
        metadata = document.metadata
        index = state.evidence.index(document) + 1
        label = _citation_label(index, metadata)
        snippet = document.page_content.strip()[:500]
        lines.append(f"{label}\n{snippet}")
    return "\n\n".join(lines)


def _fallback_answer(state: AgentState) -> str:
    if not state.evidence:
        return REFUSAL
    lines = ["根据已检索到的制度原文，整理如下，具体以正式文件为准：", ""]
    for index, document in enumerate(state.evidence[:5], start=1):
        snippet = document.page_content.strip()[:200]
        lines.append(f"[{index}] {snippet}")
    return "\n".join(lines)


async def _stream_text(text: str) -> AsyncIterator[dict]:
    for index in range(0, len(text), 48):
        yield {"type": "delta", "content": text[index : index + 48]}


def _is_chat_followup(question: str) -> bool:
    """判断是否为承接上一轮闲聊的追问，包括"展开说说第三点"这类指代式追问。"""
    text = re.sub(r"\s+", "", question or "")
    if not text.startswith(FOLLOWUP_PREFIXES):
        return False
    if len(text) <= 6:
        return True
    return bool(re.search(r"第[一二三四五六七八九十两\d]+[点条个方面项]", text))


async def _classify_intent(
    model, question: str, history: list | None, prev_intent: str | None = None
) -> tuple[str, int, str]:
    """判断本轮是正常交流还是知识库问答，返回意图、耗时与判定来源。"""
    messages = [SystemMessage(content=INTENT_SYSTEM_PROMPT)]
    for message in (history or [])[-INTENT_HISTORY_MESSAGES:]:
        content = str(getattr(message, "content", "") or "")[:300]
        if content:
            messages.append(type(message)(content=content))
    messages.append(HumanMessage(content=question + _no_think_suffix(model)))
    started = time.perf_counter()
    source = "model"
    try:
        bound = (
            model.bind(max_tokens=INTENT_MAX_TOKENS, temperature=0)
            if hasattr(model, "bind")
            else model
        )
        response = await asyncio.wait_for(
            bound.ainvoke(messages), timeout=INTENT_TIMEOUT_SECONDS
        )
        raw = str(getattr(response, "content", "") or "")
        label = re.sub(r"<think>.*?</think>", "", raw, flags=re.S | re.I).strip()
        subject = re.search(
            r"主题\s*[=:：]\s*(assistant|policy|general|助手|制度|通用)", label, re.I
        )
        need = re.search(r"检索\s*[=:：]\s*(yes|no|是|否)", label, re.I)
        upper = label.upper()
        if not label:
            logger.warning("意图识别返回空内容，回落为知识库问答")
            source = "fallback"
            intent = "kb"
        elif subject:
            intent = "kb" if subject.group(1).lower() == "policy" else "chat"
        elif need:
            intent = "kb" if need.group(1).lower() in {"yes", "是"} else "chat"
        elif "CHAT" in upper or "正常交流" in label or "闲聊" in label:
            intent = "chat"
        else:
            intent = "kb"
    except Exception as exc:  # noqa: BLE001 —— 分类失败不应阻断问答
        logger.warning("意图识别失败，回落为知识库问答：%s", exc)
        source = "fallback"
        intent = "kb"
    if prev_intent == "chat" and intent == "kb" and _is_chat_followup(question):
        intent = "chat"
        source = "context"
    return intent, int((time.perf_counter() - started) * 1000), source


async def _check_evidence(
    model, question: str, evidence: list, timeout: int = 15
) -> tuple[bool, int]:
    """校验检索资料能否回答当前问题；判定失败时放行，避免误拒答。"""
    snippets = "\n".join(
        f"[{index}] {getattr(doc, 'page_content', '')[:300]}"
        for index, doc in enumerate(evidence[:4], start=1)
    )
    messages = [
        SystemMessage(content=EVIDENCE_CHECK_PROMPT),
        HumanMessage(
            content=f"问题：{question}\n资料：\n{snippets}" + _no_think_suffix(model)
        ),
    ]
    started = time.perf_counter()
    try:
        bound = (
            model.bind(max_tokens=8, temperature=0)
            if hasattr(model, "bind")
            else model
        )
        response = await asyncio.wait_for(bound.ainvoke(messages), timeout=timeout)
        raw = str(getattr(response, "content", "") or "")
        label = re.sub(r"<think>.*?</think>", "", raw, flags=re.S | re.I).strip()
        relevant = not (label.startswith("否") or label.upper().startswith("NO"))
    except Exception as exc:  # noqa: BLE001 —— 校验失败不阻断作答
        logger.warning("检索相关性校验失败，按相关处理：%s", exc)
        relevant = True
    return relevant, int((time.perf_counter() - started) * 1000)


async def _execute_retrieval(
    state: AgentState,
    preset: StrategyPreset | None,
    *,
    query: str,
    strategy: str,
    call_id: str,
    round_no: int,
) -> dict:
    """执行一次检索并把证据回填到对话，返回轨迹步骤。"""
    started = time.perf_counter()
    error = ""
    try:
        documents = await retrieve_documents(
            state.kb_id, preset, state.scope, query, strategy, None
        )
    except Exception as exc:
        documents = []
        error = str(exc)[:200]
    duration_ms = int((time.perf_counter() - started) * 1000)
    state.retrievals += 1
    fresh = []
    for document in documents:
        identity = chunk_identity(document)
        if identity in state.seen_chunks:
            continue
        if len(state.evidence) >= MAX_EVIDENCE:
            break
        state.seen_chunks.add(identity)
        state.evidence.append(document)
        fresh.append(document)
    state.messages.append(
        ToolMessage(
            content=_format_evidence(state, fresh) if not error else f"检索失败：{error}",
            tool_call_id=call_id,
        )
    )
    step = {
        "round": round_no,
        "action": "retrieve",
        "query": query[:120],
        "strategy": strategy,
        "hits": len(documents),
        "new_evidence": len(fresh),
        "duration_ms": duration_ms,
        "note": error,
    }
    state.trace.append(step)
    return step


def _forced_retrieve_call(state: AgentState, round_no: int) -> tuple[str, str, str]:
    """模型拒绝检索时，由系统构造一次兜底检索调用，返回调用编号、检索词与策略。"""
    call_id = f"forced-retrieve-{round_no}"
    state.messages.append(
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "retrieve",
                    "args": {"query": state.question, "strategy": DEFAULT_STRATEGY},
                    "id": call_id,
                    "type": "tool_call",
                }
            ],
        )
    )
    return call_id, state.question, DEFAULT_STRATEGY


async def run_agent(
    state: AgentState,
    model,
    preset: StrategyPreset | None,
    *,
    history: list | None = None,
    prev_intent: str | None = None,
    agent_question: str | None = None,
    max_rounds: int = 3,
    max_retrievals: int = 3,
    timeout_seconds: int = 90,
) -> AsyncIterator[dict]:
    """执行智能问答决策循环，逐条产出轨迹与回答片段。"""
    intent, intent_ms, intent_source = await _classify_intent(
        model, state.question, history, prev_intent
    )
    state.intent = intent
    intent_step = {
        "round": 0,
        "action": "intent",
        "intent": intent,
        "intent_source": intent_source,
        "duration_ms": intent_ms,
        "note": "正常交流，可直接作答" if intent == "chat" else "知识库问答，需先检索",
    }
    state.trace.append(intent_step)
    yield {"type": "step", "step": intent_step}

    tool_ready = intent == "kb" and hasattr(model, "bind_tools")
    bound = model.bind_tools(TOOL_SCHEMAS) if tool_ready else model
    messages = [SystemMessage(content=AGENT_SYSTEM_PROMPT)]
    if history:
        messages.extend(history)
    messages.append(SystemMessage(content=intent_instruction(intent)))
    messages.append(
        HumanMessage(content=(agent_question or state.question) + _no_think_suffix(model))
    )
    state.messages = messages

    for round_no in range(1, max_rounds + 1):
        state.rounds = round_no
        if intent == "kb" and state.evidence and not state.relevance_checked:
            state.relevance_checked = True
            relevant, check_ms = await _check_evidence(
                model, agent_question or state.question, state.evidence
            )
            check_step = {
                "round": round_no,
                "action": "relevance",
                "relevant": relevant,
                "duration_ms": check_ms,
                "note": "资料与问题相关" if relevant else "资料与问题无关，直接拒答",
            }
            state.trace.append(check_step)
            yield {"type": "step", "step": check_step}
            if not relevant:
                state.final_answer = REFUSAL
                state.evidence.clear()
                yield {"type": "citations", "citations": []}
                async for event in _stream_text(REFUSAL):
                    yield event
                return
        forced = round_no >= max_rounds or state.retrievals >= max_retrievals
        if forced:
            state.messages.append(SystemMessage(content=FORCE_ANSWER_PROMPT))
        use_stream = forced or intent == "chat" or bool(state.evidence)
        streamed = False
        response = None
        if use_stream:
            text_parts: list[str] = []
            pending_calls: dict[int, dict[str, str]] = {}
            try:
                async with asyncio.timeout(max(timeout_seconds, 5)):
                    async for chunk in bound.astream(state.messages):
                        piece = str(getattr(chunk, "content", "") or "")
                        if piece:
                            text_parts.append(piece)
                            yield {"type": "delta", "content": piece}
                        for index, item in enumerate(
                            getattr(chunk, "tool_call_chunks", None) or []
                        ):
                            slot = pending_calls.setdefault(
                                int(item.get("index") or index),
                                {"id": "", "name": "", "args": ""},
                            )
                            slot["id"] = item.get("id") or slot["id"]
                            slot["name"] += item.get("name") or ""
                            raw_args = item.get("args")
                            if isinstance(raw_args, str):
                                slot["args"] += raw_args
            except asyncio.TimeoutError:
                state.failed = "智能问答超时"
                break
            except Exception as exc:  # noqa: BLE001 —— 单轮模型调用失败交由外层兜底
                state.failed = str(exc)
                break
            tool_calls = []
            for slot in pending_calls.values():
                try:
                    args = json.loads(slot["args"] or "{}")
                except ValueError:
                    args = {}
                tool_calls.append(
                    {"id": slot["id"] or slot["name"], "name": slot["name"], "args": args}
                )
            response = AIMessage(content="".join(text_parts), tool_calls=tool_calls)
            streamed = bool(text_parts)
        else:
            try:
                response = await asyncio.wait_for(
                    bound.ainvoke(state.messages), timeout=max(timeout_seconds, 5)
                )
            except asyncio.TimeoutError:
                state.failed = "智能问答超时"
                break
            except Exception as exc:
                state.failed = str(exc)
                break
            tool_calls = list(getattr(response, "tool_calls", None) or [])
        state.messages.append(response)

        if not tool_calls or forced:
            content = str(getattr(response, "content", "") or "").strip()
            if (
                intent == "kb"
                and not state.evidence
                and state.retrievals < max_retrievals
                and not forced
            ):
                if not state.nudged:
                    state.nudged = True
                    state.messages.append(SystemMessage(content=RETRIEVE_FIRST_PROMPT))
                    continue
                call_id, query, strategy = _forced_retrieve_call(state, round_no)
                step = await _execute_retrieval(
                    state,
                    preset,
                    query=query,
                    strategy=strategy,
                    call_id=call_id,
                    round_no=round_no,
                )
                yield {"type": "step", "step": step}
                continue
            state.final_answer = content or (
                REFUSAL if not state.evidence else _fallback_answer(state)
            )
            step = {
                "round": round_no,
                "action": "answer",
                "evidence_count": len(state.evidence),
                "note": (
                    "强制作答"
                    if forced
                    else ("闲聊直接作答" if intent == "chat" else "模型直接作答")
                ),
            }
            state.trace.append(step)
            yield {"type": "step", "step": step}
            if not streamed:
                async for event in _stream_text(state.final_answer):
                    yield event
            return

        for call in tool_calls:
            name = str(call.get("name") or "")
            args = call.get("args") or {}
            call_id = str(call.get("id") or name)
            if name == "retrieve":
                if state.retrievals >= max_retrievals:
                    state.messages.append(
                        ToolMessage(content="检索次数已达上限，请基于已有证据作答。", tool_call_id=call_id)
                    )
                    continue
                query = str(args.get("query") or state.question)
                strategy = str(args.get("strategy") or DEFAULT_STRATEGY)
                step = await _execute_retrieval(
                    state,
                    preset,
                    query=query,
                    strategy=strategy,
                    call_id=call_id,
                    round_no=round_no,
                )
                yield {"type": "step", "step": step}
            elif name == "ask_clarification":
                question = str(args.get("question") or "").strip() or "请补充问题涉及的具体事项或时间范围。"
                state.clarifications += 1
                state.final_answer = question
                step = {
                    "round": round_no,
                    "action": "clarify",
                    "note": question[:120],
                }
                state.trace.append(step)
                yield {"type": "step", "step": step}
                async for event in _stream_text(question):
                    yield event
                return
            else:
                state.messages.append(
                    ToolMessage(content=f"不支持的工具：{name}", tool_call_id=call_id)
                )

    if not state.final_answer:
        if state.evidence:
            try:
                final_messages = state.messages + [SystemMessage(content=FORCE_ANSWER_PROMPT)]
                response = await asyncio.wait_for(
                    model.ainvoke(final_messages), timeout=max(timeout_seconds, 5)
                )
                state.final_answer = str(getattr(response, "content", "") or "").strip()
            except Exception as exc:
                state.failed = state.failed or str(exc)
            if not state.final_answer:
                state.final_answer = _fallback_answer(state)
        else:
            state.final_answer = REFUSAL
        step = {
            "round": state.rounds,
            "action": "answer",
            "evidence_count": len(state.evidence),
            "note": "循环结束后的兜底作答" if state.evidence else "无可用依据",
        }
        state.trace.append(step)
        yield {"type": "step", "step": step}
        async for event in _stream_text(state.final_answer):
            yield event
