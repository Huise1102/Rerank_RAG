"""Run the original LangChain pipeline on the 100-question set with Qwen3 THINKING ENABLED.
No project code is modified: chat_service.build_chain is wrapped to drop "/no_think" in the
answer-generation prompt, and build_chat_model is wrapped to raise max_tokens to 8000 (same as the
Dify run). The follow-up rewrite step keeps /no_think (same as Dify).

    cd <project> && backend-venv/bin/python dify迁移/run_qa_think.py results_orig_think_20261231.jsonl
"""
import asyncio, importlib.util, sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1] / "基于LangChain的校园RAG知识库系统"
if not PROJECT.exists():
    PROJECT = Path(__file__).resolve().parents[1]  # fallback when run inside server's project/dify迁移/
RUN_QA = PROJECT / "测试语料" / "问答测试_20261123" / "scripts" / "run_qa.py"
spec = importlib.util.spec_from_file_location("run_qa", RUN_QA)
run_qa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_qa)          # top-level imports only (main guarded by __name__)

from src.services import chat_service    # noqa: E402

_orig_chain = chat_service.build_chain
_orig_model = chat_service.build_chat_model
chat_service.build_chain = lambda llm, no_think=False, strict=False: _orig_chain(llm, no_think=False, strict=strict)
chat_service.build_chat_model = lambda config, *a, **kw: _orig_model({**config, "max_tokens": 8000}, *a, **kw)
print("PATCHED: thinking enabled for answer generation, max_tokens=8000", flush=True)

asyncio.run(run_qa.main())
