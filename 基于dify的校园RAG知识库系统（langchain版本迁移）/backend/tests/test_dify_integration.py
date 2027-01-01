"""Stage C unit tests for Dify provider config, citation normalization, and lifecycle sync."""
import asyncio

from src.generation.llm import active_model_name, llm_available
from src.schemas.knowledge import ModelConfigRequest
from src.services.dify_client import (
    normalize_dify_citations,
    resolve_dify_kb_name,
    strip_dify_footer,
)
from src.services.dify_sync_service import sync_document_removed
from src.services.setting_service import active_endpoint, default_model_config


def test_dify_provider_config_and_endpoint():
    req = ModelConfigRequest(
        provider="dify",
        api_base_url="https://api.deepseek.com/v1",
        api_model="deepseek-chat",
        ollama_base_url="http://127.0.0.1:11434",
        ollama_model="qwen3:8b",
        vllm_base_url="http://127.0.0.1:8000/v1",
        vllm_model="qwen3-30b-a3b",
        dify_base_url="http://127.0.0.1:8080/",
        temperature=0.1,
        max_tokens=4096,
    )
    cfg = req.model_dump()
    url, model = active_endpoint(cfg)
    assert url == "http://127.0.0.1:8080"
    assert model == "dify-chatflow"
    assert active_model_name(cfg) == "dify-chatflow"
    assert "dify_base_url" in default_model_config()


def test_normalize_dify_citations():
    raw = [
        {
            "index": 1,
            "doc_title": "学生手册",
            "doc_no": None,
            "version_label": "v1",
            "effective_date": "2026-11-13",
            "article_no": "第十八条",
            "page": 165,
            "document_id": 3,
        }
    ]
    cites = normalize_dify_citations(raw)
    assert len(cites) == 1
    assert cites[0]["document_id"] == 3
    assert cites[0]["preview_url"] == "/api/v1/documents/3/preview"
    assert "《学生手册》" in cites[0]["label"]
    assert "第十八条" in cites[0]["label"]


def test_strip_dify_footer():
    text = (
        "旷课累计达50学时作退学处理 [1]。\n\n"
        "> 本回答由系统根据知识库自动生成，仅供参考，具体以正式文件为准。"
    )
    assert strip_dify_footer(text) == "旷课累计达50学时作退学处理 [1]。"


def test_resolve_kb_name_defaults():
    assert resolve_dify_kb_name(3) == "学生管理规定"
    assert resolve_dify_kb_name(4) == "综合类文件汇编"
    assert resolve_dify_kb_name(99, "学生管理制度") == "学生管理规定"


def test_sync_noop_when_unconfigured():
    res = asyncio.run(sync_document_removed(999, "测试文档", 1))
    assert res["synced"] is False
    assert res["reason"] == "not_configured"


def test_llm_available_dify(monkeypatch):
    from src.core import config as cfg_mod

    monkeypatch.setattr(cfg_mod.settings, "dify_fast_api_key", "")
    monkeypatch.setattr(cfg_mod.settings, "dify_deep_api_key", "")
    assert llm_available({"provider": "dify"}) is False
    monkeypatch.setattr(cfg_mod.settings, "dify_fast_api_key", "app-test")
    assert llm_available({"provider": "dify"}) is True
