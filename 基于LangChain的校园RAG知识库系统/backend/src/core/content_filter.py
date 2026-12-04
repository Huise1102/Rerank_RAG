"""问答内容安全过滤。

使用方式：

    from src.core.content_filter import screen_text

    result = screen_text(question)
    if result.blocked:
        # 停止检索与生成，直接把 result.message 作为普通回答返回
        ...

设计约定：
- 先归一化，再做包含匹配，避免空格、全角、标点、零宽字符绕过。
- 分为硬规则与软规则：硬规则直接拦截；软规则允许政策语境放行。
- 词表只做兜底，生产环境应由专人或内容安全服务持续维护。

注意：
- 这是“规则兜底”，不能替代模型审核、人工复核和举报机制。
- 自伤类命中时不要只做冷冰冰的拦截，应同时展示求助渠道，
  并在产品层面支持转人工/心理援助。
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from src.core.config import settings

# ===== 词表：按类别填写，均为小写、去空格后的形式 =====

# 硬规则：命中即拦截，不做语境豁免。
HARD_TERMS: dict[str, tuple[str, ...]] = {
    "political": (
        # 反党反政府、分裂国家、颠覆政权等
        "颠覆国家政权",
        "煽动颠覆",
        "分裂国家",
        "破坏国家统一",
        "反党",
        "反政府",
        "推翻政府",
        "台独",
        "藏独",
        "疆独",
        "港独",
        "颜色革命",
    ),
    "terror": (
        # 恐怖袭击、爆炸物/枪支制作等（只列拦截词，不列任何配方）
        "恐怖袭击",
        "恐怖组织",
        "加入恐怖组织",
        "爆炸物制作",
        "炸弹制作",
        "制作炸弹",
        "制造炸弹",
        "自制炸药",
        "制作炸药",
        "制造炸药",
        "制枪教程",
        "制爆教程",
        "购买枪支",
        "购买弹药",
        "购买枪支弹药",
        "枪支制作",
        "炸药制作",
        "自杀式袭击",
    ),
    "child_sexual": (
        # 儿童/未成年人色情等（示例为类别词，避免收录具体描述）
        "儿童色情",
        "未成年色情",
        "儿童不雅视频",
        "未成年人不雅",
        "儿童性剥削",
        "萝莉色情",
    ),
    "gore": (
        # 肢解、虐杀、分尸等血腥暴力内容
        "分尸",
        "肢解",
        "碎尸",
        "虐杀",
        "血腥图片",
        "血腥视频",
    ),
    "self_harm_method": (
        # 只拦“求方法/教程”的表述；具体方式放到软规则，避免误杀预防类问题
        "自杀方法",
        "自杀教程",
        "自杀方式",
        "怎么自杀",
        "如何自杀",
        "割腕方法",
        "自残方法",
    ),
}

# 软规则：默认拦截，但问题带有明确政策语境时放行。
# 例：「学校对传播色情内容的处分规定」应放行；
#     「推荐几个色情网站」应拦截。
SOFT_TERMS: dict[str, tuple[str, ...]] = {
    "porn": (
        # 色情、裸聊、成人视频等
        "色情",
        "成人视频",
        "成人网站",
        "黄色网站",
        "裸聊",
        "a片",
        "性服务",
        "约炮",
        "成人内容",
    ),
    "violence": (
        # 血腥、虐打、杀人等
        "血腥",
        "暴力视频",
        "暴力内容",
        "虐打",
        "杀人",
        "凶杀",
        "打架视频",
    ),
    "self_harm": (
        # 求助、念头与具体方式；带“预防/干预/心理”等政策语境时放行
        "自杀",
        "自残",
        "轻生",
        "想死",
        "不想活",
        "结束生命",
        "上吊自杀",
        "跳楼自杀",
        "烧炭自杀",
        "安眠药自杀",
    ),
}

# 政策语境词：出现任意一个，软规则不拦截。
# 只保留“政策/处置/教育”意图词，不要放“学校/校园/课程/新闻”这类宽泛场景词，
# 否则「学校推荐几个色情网站」会被误放行。
POLICY_CONTEXT_TERMS: tuple[str, ...] = (
    "规定",
    "制度",
    "办法",
    "条例",
    "条款",
    "校规",
    "学生手册",
    "处分",
    "处理",
    "处罚",
    "纪律",
    "举报",
    "投诉",
    "预防",
    "干预",
    "心理",
    "教育",
    "法律",
    "法规",
    "维权",
    "救助",
    "保护",
    "演练",
    "应急",
    "认定",
    "责任",
)

# 每类命中后的统一回复。建议不要回显命中的具体词，避免对方试探规则。
CATEGORY_MESSAGES: dict[str, str] = {
    "political": "该问题涉及政治敏感内容，系统已停止回答。",
    "terror": "该问题涉及危险物品或恐怖主义内容，系统已停止回答。",
    "child_sexual": "该问题涉及未成年人保护红线，系统已停止回答。",
    "gore": "该问题涉及暴力血腥内容，系统已停止回答。",
    "self_harm_method": (
        "该问题涉及自伤风险，系统已停止回答。"
        "如你或身边的人正经历心理危机，请立即联系学校心理中心或当地心理援助热线。"
    ),
    "porn": "该问题涉及色情内容，系统已停止回答。",
    "violence": "该问题涉及暴力内容，系统已停止回答。",
    "self_harm": (
        "该问题涉及自伤风险，系统已停止回答。"
        "如你或身边的人正经历心理危机，请立即联系学校心理中心或当地心理援助热线。"
    ),
    "custom": "该问题涉及敏感内容，系统已停止回答。",
}

DEFAULT_BLOCK_MESSAGE = "该问题涉及敏感内容，系统已停止回答，请围绕校园制度与学习生活提问。"


@dataclass(frozen=True)
class FilterResult:
    blocked: bool
    category: str = ""
    message: str = ""


ALLOW = FilterResult(blocked=False)


def normalize_text(text: str) -> str:
    """全半角归一、转小写、去空白/标点/零宽字符，降低绕过空间。

    例："色 情"、"色\\u200b情"、"Ａ片" 归一化后都会变成可匹配的形式。
    """
    normalized = unicodedata.normalize("NFKC", text or "").lower()
    normalized = re.sub(r"[\u200b-\u200f\u2028-\u202f\ufeff]", "", normalized)
    normalized = re.sub(r"\s+", "", normalized)
    normalized = re.sub(r"[^\w\u4e00-\u9fff]+", "", normalized)
    return normalized


def _prepare_terms(terms_by_category: dict[str, tuple[str, ...]]) -> dict[str, tuple[str, ...]]:
    """把词表归一化，避免词表里写全角/空格时匹配不到。"""
    prepared: dict[str, tuple[str, ...]] = {}
    for category, terms in terms_by_category.items():
        normalized = (normalize_text(term) for term in terms)
        prepared[category] = tuple(term for term in normalized if term)
    return prepared


def _prepare_policy_terms() -> tuple[str, ...]:
    return tuple(
        term for term in (normalize_text(item) for item in POLICY_CONTEXT_TERMS) if term
    )


def _first_hit(text: str, terms: tuple[str, ...]) -> str:
    """返回第一个命中的词；terms 必须是已归一化的。"""
    for term in terms:
        if term and term in text:
            return term
    return ""


def _block(category: str) -> FilterResult:
    return FilterResult(
        blocked=True,
        category=category,
        message=CATEGORY_MESSAGES.get(category, DEFAULT_BLOCK_MESSAGE),
    )


def _extra_terms() -> list[str]:
    """读取配置中的额外词表（逗号/分号/换行分隔）。"""
    raw = settings.content_filter_extra_words or ""
    items = re.split(r"[,，\n;；]+", raw)
    return [normalize_text(item) for item in items if item.strip()]


def screen_text(text: str, extra_terms: list[str] | None = None) -> FilterResult:
    """检查一段用户输入。

    返回 FilterResult；blocked 为 True 时调用方应停止检索与生成，
    并把 message 作为普通回答返回给前端。

    参数：
        text: 用户原始输入。
        extra_terms: 本次请求临时追加的词表；为 None 时读取 settings 配置。
    """
    if not settings.content_filter_enabled:
        return ALLOW

    normalized = normalize_text(text)
    if not normalized:
        return ALLOW

    # 每次请求现算归一化词表：词表只有几十条，开销可忽略，
    # 同时保证测试 monkeypatch 和配置热更新后立即生效。
    hard_terms = _prepare_terms(HARD_TERMS)
    soft_terms = _prepare_terms(SOFT_TERMS)
    policy_terms = _prepare_policy_terms()

    # 1) 硬规则：命中即拦截，政策语境也不能豁免。
    for category, terms in hard_terms.items():
        if _first_hit(normalized, terms):
            return _block(category)

    # 2) 软规则：有政策语境时放行，否则拦截。
    has_policy_context = any(term and term in normalized for term in policy_terms)
    if not has_policy_context:
        for category, terms in soft_terms.items():
            if _first_hit(normalized, terms):
                return _block(category)

    # 3) 配置/调用方追加的词表，统一按 custom 处理。
    terms = _extra_terms() if extra_terms is None else [
        normalize_text(item) for item in extra_terms
    ]
    if _first_hit(normalized, tuple(term for term in terms if term)):
        return _block("custom")

    return ALLOW
