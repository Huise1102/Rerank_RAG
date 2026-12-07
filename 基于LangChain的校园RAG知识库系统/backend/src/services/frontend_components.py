"""前端展示组件注册表与开关配置。

配置只控制界面展示，不改变检索、生成、权限和日志行为。
"""

import time
from copy import deepcopy
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import SystemSetting

SETTING_KEY = "frontend_components"
CLIENTS = ("admin", "user", "mobile")

COMPONENT_REGISTRY: list[dict[str, Any]] = [
    {
        "key": "citation_trace",
        "name": "引用溯源",
        "category": "问答展示",
        "clients": ["admin", "user", "mobile"],
        "location": "回答气泡底部",
        "description": "展开后显示本次回答引用的文档片段、标题、文号、版本和页码，点击片段可查看原文。",
        "off_behavior": "隐藏引用溯源入口和列表；回答里的 [n] 仍保留，点击 [n] 仍可打开引用原文。",
        "policy": "normal",
        "default": {"admin": True, "user": True, "mobile": True},
    },
    {
        "key": "retrieval_detail",
        "name": "检索详情",
        "category": "问答展示",
        "clients": ["admin", "user", "mobile"],
        "location": "问答工具栏 + 回答气泡底部",
        "description": "显示本次回答的向量召回、关键词召回、融合、精排、耗时和命中文档。",
        "off_behavior": "隐藏工具栏和回答下方的检索详情入口，不影响检索与生成。",
        "policy": "normal",
        "default": {"admin": True, "user": True, "mobile": True},
    },
    {
        "key": "decision_trace",
        "name": "决策轨迹",
        "category": "智能问答",
        "clients": ["admin", "user", "mobile"],
        "location": "智能问答回答气泡底部",
        "description": "显示智能问答的检索轮次、工具调用和决策过程。",
        "off_behavior": "隐藏决策轨迹入口和抽屉，智能问答仍正常运行。",
        "policy": "normal",
        "default": {"admin": True, "user": True, "mobile": True},
    },
    {
        "key": "answer_disclaimer",
        "name": "回答免责声明",
        "category": "合规提示",
        "clients": ["admin", "user", "mobile"],
        "location": "回答气泡底部",
        "description": "在每条回答下方显示固定免责声明，提示回答仅供参考、以正式文件为准。",
        "off_behavior": "隐藏免责声明；回答内容仍正常生成，但合规提示消失。",
        "policy": "recommended_on",
        "default": {"admin": True, "user": True, "mobile": True},
    },
    {
        "key": "message_strategy",
        "name": "策略标签",
        "category": "问答展示",
        "clients": ["admin", "user", "mobile"],
        "location": "回答气泡底部",
        "description": "显示本次回答使用的检索策略，例如向量召回、混合检索、缓存命中。",
        "off_behavior": "隐藏策略标签，不改变实际检索策略。",
        "policy": "normal",
        "default": {"admin": True, "user": True, "mobile": True},
    },
    {
        "key": "cache_badge",
        "name": "热点缓存标签",
        "category": "问答展示",
        "clients": ["admin", "user", "mobile"],
        "location": "回答头部",
        "description": "回答命中热点缓存时显示“热点缓存”标记，提示本次响应来自缓存。",
        "off_behavior": "隐藏缓存标记，缓存本身仍然生效。",
        "policy": "normal",
        "default": {"admin": True, "user": True, "mobile": True},
    },
    {
        "key": "agent_status",
        "name": "智能问答状态",
        "category": "智能问答",
        "clients": ["admin", "user", "mobile"],
        "location": "回答头部",
        "description": "智能问答进行中显示当前检索轮次或状态，例如正在检索、正在整理答案。",
        "off_behavior": "隐藏实时状态文字，智能问答仍正常运行。",
        "policy": "normal",
        "default": {"admin": True, "user": True, "mobile": True},
    },
    {
        "key": "qa_settings",
        "name": "问答设置",
        "category": "问答设置",
        "clients": ["admin", "user", "mobile"],
        "location": "顶部工具栏 / 问答设置面板",
        "description": "统一控制知识库选择和问答策略两个设置项。",
        "off_behavior": "隐藏知识库选择和问答策略；问答自动检索全部可见知识库，并使用系统默认策略。",
        "policy": "normal",
        "default": {"admin": True, "user": True, "mobile": True},
    },
    {
        "key": "agent_switch",
        "name": "智能问答开关",
        "category": "智能问答",
        "clients": ["admin", "user", "mobile"],
        "location": "输入框上方 / 疑难反馈左侧",
        "description": "在输入框上方显示智能问答按钮，位于疑难反馈左侧；是否可用仍受管理员白名单控制。",
        "off_behavior": "隐藏智能问答开关，用户无法主动切换；是否开放仍由智能问答设置决定。",
        "policy": "normal",
        "default": {"admin": True, "user": True, "mobile": True},
    },
]


def component_by_key(key: str) -> dict[str, Any] | None:
    for component in COMPONENT_REGISTRY:
        if component["key"] == key:
            return component
    return None


def default_items() -> dict[str, dict[str, bool]]:
    items: dict[str, dict[str, bool]] = {}
    for component in COMPONENT_REGISTRY:
        items[component["key"]] = {
            client: bool(component["default"].get(client, True))
            for client in component["clients"]
        }
    return items


def default_settings() -> dict[str, Any]:
    return {"version": 1, "updated_at": "", "items": default_items()}


def merge_settings(stored: Any) -> dict[str, Any]:
    """把数据库中的覆盖值合并到默认配置上，忽略未知 key 和非法类型。"""
    settings = default_settings()
    if not isinstance(stored, dict):
        return settings

    raw_items = stored.get("items")
    if isinstance(raw_items, dict):
        for component in COMPONENT_REGISTRY:
            key = component["key"]
            raw = raw_items.get(key)
            if not isinstance(raw, dict):
                continue
            for client in component["clients"]:
                value = raw.get(client)
                if isinstance(value, bool):
                    settings["items"][key][client] = value

        # 兼容旧配置：原来分开的“问答策略”和“知识库选择”合并为“问答设置”。
        qa_raw = raw_items.get("qa_settings")
        for client in ("admin", "user", "mobile"):
            if isinstance(qa_raw, dict) and isinstance(qa_raw.get(client), bool):
                continue
            legacy_values = []
            for legacy_key in ("strategy_selector", "kb_selector"):
                legacy = raw_items.get(legacy_key)
                if isinstance(legacy, dict) and isinstance(legacy.get(client), bool):
                    legacy_values.append(legacy[client])
            if legacy_values:
                settings["items"]["qa_settings"][client] = all(legacy_values)

    updated_at = stored.get("updated_at")
    if isinstance(updated_at, str):
        settings["updated_at"] = updated_at
    return settings


def validate_updates(items: Any) -> dict[str, dict[str, bool]]:
    """校验批量开关，返回规范化后的更新内容。"""
    if not isinstance(items, dict):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="items 必须是对象")
    normalized: dict[str, dict[str, bool]] = {}
    for key, raw in items.items():
        component = component_by_key(str(key))
        if component is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"未知组件：{key}",
            )
        if not isinstance(raw, dict):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"组件 {key} 的配置必须是对象",
            )
        values: dict[str, bool] = {}
        for client, value in raw.items():
            if client not in CLIENTS:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"未知端：{client}",
                )
            if client not in component["clients"]:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"组件 {key} 不适用于 {client}",
                )
            if not isinstance(value, bool):
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"组件 {key}.{client} 必须是布尔值",
                )
            if component.get("policy") == "locked" and value is False:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"组件 {key} 不允许关闭",
                )
            values[client] = value
        if values:
            normalized[str(key)] = values
    return normalized


def apply_updates(current: dict[str, Any], updates: dict[str, dict[str, bool]]) -> dict[str, Any]:
    settings = deepcopy(current)
    for key, values in updates.items():
        settings.setdefault("items", {}).setdefault(key, {})
        for client, value in values.items():
            settings["items"][key][client] = value
    settings["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    return settings


def diff_settings(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    changes: list[str] = []
    for component in COMPONENT_REGISTRY:
        key = component["key"]
        for client in component["clients"]:
            old = before.get("items", {}).get(key, {}).get(client)
            new = after.get("items", {}).get(key, {}).get(client)
            if old != new:
                changes.append(f"{key}.{client}: {old}→{new}")
    return changes


def flatten_for_client(settings: dict[str, Any], client: str) -> dict[str, bool]:
    if client not in CLIENTS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"未知端：{client}")
    result: dict[str, bool] = {}
    for component in COMPONENT_REGISTRY:
        key = component["key"]
        if client not in component["clients"]:
            continue
        result[key] = bool(settings.get("items", {}).get(key, {}).get(client, True))
    return result


def registry_payload(settings: dict[str, Any]) -> list[dict[str, Any]]:
    payload: list[dict[str, Any]] = []
    for component in COMPONENT_REGISTRY:
        item = {key: value for key, value in component.items() if key != "default"}
        item["default"] = dict(component["default"])
        item["enabled"] = {
            client: bool(settings.get("items", {}).get(component["key"], {}).get(client, True))
            for client in component["clients"]
        }
        payload.append(item)
    return payload


async def get_frontend_settings(db: AsyncSession) -> dict[str, Any]:
    row = await db.get(SystemSetting, SETTING_KEY)
    return merge_settings(row.value if row else None)


async def update_frontend_settings(
    db: AsyncSession, updates: dict[str, dict[str, bool]]
) -> dict[str, Any]:
    validated = validate_updates(updates)
    current = await get_frontend_settings(db)
    updated = apply_updates(current, validated)
    row = await db.get(SystemSetting, SETTING_KEY)
    if row is None:
        db.add(SystemSetting(key=SETTING_KEY, value=updated))
    else:
        row.value = updated
    await db.commit()
    return updated


async def reset_frontend_settings(db: AsyncSession) -> dict[str, Any]:
    settings = default_settings()
    settings["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    row = await db.get(SystemSetting, SETTING_KEY)
    if row is None:
        db.add(SystemSetting(key=SETTING_KEY, value=settings))
    else:
        row.value = settings
    await db.commit()
    return settings
