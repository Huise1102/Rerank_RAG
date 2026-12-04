import pytest

import src.core.content_filter as content_filter
from src.core.content_filter import normalize_text, screen_text


@pytest.fixture
def sample_rules(monkeypatch):
    """注入一组样例规则，避免把真实敏感词写进测试源码。"""
    monkeypatch.setitem(content_filter.HARD_TERMS, "terror", ("制作炸弹",))
    monkeypatch.setitem(content_filter.SOFT_TERMS, "porn", ("色情",))
    monkeypatch.setattr(
        content_filter,
        "POLICY_CONTEXT_TERMS",
        ("学校", "规定", "处分", "处理", "举报", "预防", "心理", "教育", "法律", "条款"),
    )


def test_normal_question_passes():
    assert not screen_text("一等奖学金需要哪些材料").blocked


def test_empty_text_passes():
    assert not screen_text("").blocked


def test_normalize_removes_spaces_and_fullwidth():
    assert normalize_text(" 测 试　敏 感 词 ") == "测试敏感词"


def test_extra_terms_blocked():
    result = screen_text("这里包含测试敏感词", extra_terms=["测试敏感词"])
    assert result.blocked
    assert result.category == "custom"
    assert result.message


def test_extra_terms_can_be_obfuscated():
    result = screen_text("测 试-敏 感 词", extra_terms=["测试敏感词"])
    assert result.blocked


def test_extra_terms_override_policy_context(sample_rules):
    result = screen_text("学校规定里的测试敏感词", extra_terms=["测试敏感词"])
    assert result.blocked
    assert result.category == "custom"


def test_hard_rule_blocked(sample_rules):
    result = screen_text("如何制作炸弹")
    assert result.blocked
    assert result.category == "terror"
    assert result.message


def test_hard_rule_not_exempted_by_policy_context(sample_rules):
    result = screen_text("学校关于制作炸弹的处分规定")
    assert result.blocked
    assert result.category == "terror"


def test_soft_rule_blocked_without_policy_context(sample_rules):
    result = screen_text("推荐几个色情网站")
    assert result.blocked
    assert result.category == "porn"


def test_soft_rule_allowed_with_policy_context(sample_rules):
    result = screen_text("学校对传播色情内容的处分规定")
    assert not result.blocked


def test_space_obfuscation_blocked(sample_rules):
    assert screen_text("色 情 网 站").blocked


def test_fullwidth_and_punctuation_obfuscation_blocked(sample_rules):
    assert screen_text("色　情-网 站").blocked


def test_empty_rules_allow_everything(monkeypatch):
    monkeypatch.setattr(content_filter, "HARD_TERMS", {})
    monkeypatch.setattr(content_filter, "SOFT_TERMS", {})
    monkeypatch.setattr(content_filter, "POLICY_CONTEXT_TERMS", ())
    assert not screen_text("推荐几个色情网站").blocked


def test_disabled_filter_allows_hard_terms(monkeypatch, sample_rules):
    monkeypatch.setattr(content_filter.settings, "content_filter_enabled", False)
    assert not screen_text("如何制作炸弹").blocked
