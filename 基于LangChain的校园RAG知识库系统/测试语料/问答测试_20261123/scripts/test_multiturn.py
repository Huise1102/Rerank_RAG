"""智能问答多轮回归：验证追问意图、检索开关与问题改写。

用法（服务器上）：
    cd /root/autodl-tmp/rag/project/backend
    LLM_PROVIDER=vllm VLLM_BASE_URL=http://127.0.0.1:8000/v1 VLLM_MODEL=qwen3-30b-a3b \
    EMBEDDING_DEVICE=cpu /root/autodl-tmp/rag/rag-venv/bin/python \
    ../测试语料/问答测试_20261123/scripts/test_multiturn.py
"""

import asyncio
import json
import os
import sys
from pathlib import Path

BACKEND = Path(os.environ.get("RAG_BACKEND", "/root/autodl-tmp/rag/project/backend"))
os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))

from sqlalchemy import select  # noqa: E402

from src.db.models import User  # noqa: E402
from src.db.session import async_session_factory  # noqa: E402
from src.schemas.chat import ChatRequest  # noqa: E402
from src.services.agent_service import stream_deep_answer  # noqa: E402
from src.services.chat_service import prepare_deep_chat  # noqa: E402

KB_ID = 3
STRATEGY_ID = 1
USER_ID = 1

# (轮次问题列表, 最后一轮期望意图, 最后一轮引用期望："none" / "some")
CASES = [
    (["你好"], "chat", "none"),
    (["你是什么模型"], "chat", "none"),
    (["你是什么模型", "详细说说"], "chat", "none"),
    (["你能做什么？请分成三点说明", "展开说说第三点"], "chat", "none"),
    (["你能做什么", "继续"], "chat", "none"),
    (["你能做什么", "请假流程"], "kb", "some"),
    (["学生请假最长可以请多久？"], "kb", "some"),
    (["学生请假最长可以请多久？", "那第二条呢"], "kb", "some"),
    (["学生请假最长可以请多久？", "展开说说第三点"], "kb", "some"),
    (["学生请假最长可以请多久？", "为什么"], "kb", "some"),
    (["奖学金怎么申请？"], "kb", "some"),
    (["奖学金怎么申请？", "需要什么材料"], "kb", "some"),
    (["你有什么功能作用"], "chat", "none"),
    (["你支持语音输入吗"], "chat", "none"),
    (["你能告诉我一等奖学金获取条件吗"], "kb", "some"),
    (["帮我查一下宿舍几点关门"], "kb", "some"),
    (["谢谢"], "chat", "none"),
    (["你好", "谢谢"], "chat", "none"),
]


def parse_sse(raw: str):
    if not raw.startswith("data: "):
        return None
    try:
        return json.loads(raw[6:])
    except json.JSONDecodeError:
        return None


async def run_turn(db, user, question: str, conversation_id: int | None):
    context = await prepare_deep_chat(
        db,
        user,
        ChatRequest(
            question=question,
            kb_id=KB_ID,
            conversation_id=conversation_id,
            strategy_id=STRATEGY_ID,
            mode="deep",
        ),
    )
    citations = 0
    async for raw in stream_deep_answer(context, user):
        event = parse_sse(raw)
        if event and event.get("event") == "citations":
            citations = len(event.get("citations") or [])
    return (
        context.conversation_id,
        context.detail.get("agent_intent"),
        citations,
        context.detail.get("rewritten_question") or question,
    )


async def main():
    passed = failed = 0
    async with async_session_factory() as db:
        user = (await db.execute(select(User).where(User.id == USER_ID))).scalar_one()
        for questions, want_intent, want_citations in CASES:
            conversation_id = None
            intent = None
            citations = 0
            rewritten = ""
            for question in questions:
                conversation_id, intent, citations, rewritten = await run_turn(
                    db, user, question, conversation_id
                )
            ok = intent == want_intent
            if want_citations == "none":
                ok = ok and citations == 0
            elif want_citations == "some":
                ok = ok and citations > 0
            passed += int(ok)
            failed += int(not ok)
            mark = "PASS" if ok else "FAIL"
            print(
                f"[{mark}] {' -> '.join(questions)} | intent={intent} citations={citations} "
                f"rewritten={rewritten[:40]!r}",
                flush=True,
            )
    print(f"\n合计 {passed + failed} 条：通过 {passed}，失败 {failed}")
    return 0 if failed == 0 else 1


raise SystemExit(asyncio.run(main()))
