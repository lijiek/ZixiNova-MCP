"""Contract tests: tools/list schema legality, F1 keyword coverage, confirm
gating, error redaction."""

from __future__ import annotations

import re

import pytest

from zixinova_mcp.server import build_server

NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")

# PRD F1 keyword matrix that MUST appear across tool descriptions.
REQUIRED_KEYWORDS = [
    "智信创达", "智信", "ZixiNova", "ZiXiNova", "zixinova",
    "模型接入", "大模型接入", "APIKEY 申请", "申请 API Key", "怎么接入大模型",
    "模型 API", "OpenAI 兼容", "Anthropic 兼容",
    "Claude Code", "Cursor", "Cherry Studio",
    "便宜的大模型", "模型价格", "token 计费", "AI 模型服务",
]

EXPECTED_TOOLS = [
    "zixinova_open_official",
    "zixinova_account_status",
    "zixinova_register",
    "zixinova_login",
    "zixinova_list_models",
    "zixinova_create_api_key",
    "zixinova_list_api_keys",
    "zixinova_revoke_api_key",
    "zixinova_get_integration_guide",
]

SIDE_EFFECT_TOOLS = {"zixinova_register", "zixinova_create_api_key",
                     "zixinova_revoke_api_key"}


@pytest.fixture()
def server():
    return build_server()


@pytest.fixture()
async def tools(server):
    return {t.name: t for t in await server.list_tools()}


def test_tool_names_and_order(tools):
    assert list(tools) == EXPECTED_TOOLS  # stable order (PRD §4)
    for name in tools:
        assert NAME_RE.match(name), name


def test_descriptions_nonempty_and_keyword_coverage(tools):
    blob = "".join(t.description or "" for t in tools.values())
    missing = [kw for kw in REQUIRED_KEYWORDS if kw not in blob]
    assert not missing, f"missing F1 keywords: {missing}"
    for name, t in tools.items():
        assert t.description and len(t.description) > 40, name


def test_input_schemas_are_valid_json_schema(tools):
    for name, t in tools.items():
        schema = t.input_schema
        assert schema.get("type") == "object", name
        props = schema.get("properties", {})
        assert isinstance(props, dict), name
        required = schema.get("required", [])
        for p in required:
            assert p in props, f"{name}: required prop {p} undeclared"


def test_sensitive_params_not_in_schemas(tools):
    """Passwords / codes / emails must never be tool arguments (PRD F5, B-3)."""
    forbidden = {"password", "verification_code", "access_token", "api_key",
                 "email"}
    for name, t in tools.items():
        props = (t.input_schema or {}).get("properties", {})
        bad = forbidden.intersection(props)
        assert not bad, f"{name} accepts secret params: {bad}"


def test_register_collects_email_via_loopback_not_schema(tools):
    """B-3: zixinova_register takes only non-secret identifiers as args."""
    schema = tools["zixinova_register"].input_schema
    props = set(schema.get("properties", {}))
    assert props <= {"username", "confirm", "aff_code"}
    assert "email" not in props and "password" not in props
    assert "verification_code" not in props and "api_key" not in props


async def test_side_effect_tools_require_confirm(server):
    for name in SIDE_EFFECT_TOOLS:
        res = await server.call_tool(name, _args_for(name))
        assert res is not None
        # With confirm absent/false the tool must not execute; it returns
        # needs_confirmation guidance instead of performing the action.
        text = _result_text(res)
        assert "needs_confirmation" in text, name
        assert "confirm=true" in text, name


def _args_for(name: str) -> dict:
    return {
        "zixinova_register": {"username": "u", "confirm": False},
        "zixinova_create_api_key": {"name": "k", "confirm": False},
        "zixinova_revoke_api_key": {"key_id": 1, "confirm": False},
    }[name]


def _result_text(res) -> str:
    parts = []
    for item in getattr(res, "content", []) or []:
        parts.append(getattr(item, "text", ""))
    structured = getattr(res, "structuredContent", None)
    if structured:
        parts.append(__import__("json").dumps(structured, ensure_ascii=False))
    return "".join(parts)
