import pytest
from fastapi import HTTPException

from src.services.frontend_components import (
    COMPONENT_REGISTRY,
    apply_updates,
    default_settings,
    diff_settings,
    flatten_for_client,
    merge_settings,
    validate_updates,
)


def test_registry_contains_core_components():
    keys = {item["key"] for item in COMPONENT_REGISTRY}
    assert {"citation_trace", "retrieval_detail", "decision_trace"} <= keys


def test_registry_contains_display_components():
    keys = {item["key"] for item in COMPONENT_REGISTRY}
    assert {
        "answer_disclaimer",
        "message_strategy",
        "cache_badge",
        "agent_status",
        "strategy_selector",
        "agent_switch",
        "kb_selector",
    } <= keys


def test_defaults_are_all_enabled():
    settings = default_settings()
    for component in COMPONENT_REGISTRY:
        for client in component["clients"]:
            assert settings["items"][component["key"]][client] is True


def test_merge_empty_returns_defaults():
    assert merge_settings(None) == default_settings()
    assert merge_settings({}) == default_settings()


def test_merge_partial_override_keeps_other_clients():
    settings = merge_settings(
        {"items": {"citation_trace": {"mobile": False}}, "updated_at": "2026-12-07 21:00:00"}
    )
    assert settings["items"]["citation_trace"]["mobile"] is False
    assert settings["items"]["citation_trace"]["admin"] is True
    assert settings["items"]["citation_trace"]["user"] is True
    assert settings["items"]["retrieval_detail"]["mobile"] is True
    assert settings["updated_at"] == "2026-12-07 21:00:00"


def test_merge_ignores_unknown_and_invalid_values():
    settings = merge_settings(
        {
            "items": {
                "unknown": {"admin": False},
                "citation_trace": {"desktop": False, "mobile": "off"},
            }
        }
    )
    assert "unknown" not in settings["items"]
    assert settings["items"]["citation_trace"]["mobile"] is True
    assert "desktop" not in settings["items"]["citation_trace"]


def test_validate_rejects_unknown_component():
    with pytest.raises(HTTPException) as exc:
        validate_updates({"unknown": {"admin": False}})
    assert exc.value.status_code == 422


def test_validate_rejects_unknown_client():
    with pytest.raises(HTTPException) as exc:
        validate_updates({"citation_trace": {"desktop": False}})
    assert exc.value.status_code == 422


def test_validate_rejects_non_boolean_value():
    with pytest.raises(HTTPException) as exc:
        validate_updates({"citation_trace": {"mobile": 0}})
    assert exc.value.status_code == 422


def test_validate_accepts_partial_update():
    assert validate_updates({"citation_trace": {"mobile": False}}) == {
        "citation_trace": {"mobile": False}
    }


def test_recommended_on_component_can_be_disabled():
    assert validate_updates({"answer_disclaimer": {"mobile": False}}) == {
        "answer_disclaimer": {"mobile": False}
    }


def test_apply_and_diff_settings():
    before = default_settings()
    after = apply_updates(before, {"decision_trace": {"user": False}})
    assert after["items"]["decision_trace"]["user"] is False
    assert after["items"]["decision_trace"]["admin"] is True
    assert after["updated_at"]
    assert diff_settings(before, after) == ["decision_trace.user: True→False"]


def test_flatten_for_client():
    settings = merge_settings({"items": {"retrieval_detail": {"mobile": False}}})
    assert flatten_for_client(settings, "mobile")["retrieval_detail"] is False
    assert flatten_for_client(settings, "admin")["retrieval_detail"] is True
    with pytest.raises(HTTPException) as exc:
        flatten_for_client(settings, "desktop")
    assert exc.value.status_code == 422
