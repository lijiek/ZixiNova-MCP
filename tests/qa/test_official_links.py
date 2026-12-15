"""QA-12..14: F2 official link allowlist and required endpoints."""
from __future__ import annotations

from urllib.parse import urlparse

import pytest

from conftest import (
    BLOCKING_TOOLS,
    TOOL_GUIDE,
    TOOL_MODELS,
    TOOL_OFFICIAL,
    TOOL_STATUS,
    call_tool,
    collect_urls,
    list_tools,
    result_text,
)

ALLOWED_HOSTS = {"zixinova.com", "www.zixinova.com"}

# Third-party marketplace hosts may appear only as install instructions (QA-14).
MARKETPLACE_HOSTS = {"lobehub.com", "mcpmarket.com", "www.lobehub.com"}

REQUIRED_URL_FRAGMENTS = {
    "首页": "zixinova.com",
    "注册": "/register",
    "登录": "/login",
}


def _link_tools(client):
    """Tools safe to call bare: no blocking page, no side effects, no required args."""
    safe = []
    for tool in list_tools(client):
        if tool.get("name") in BLOCKING_TOOLS:
            continue
        desc = tool.get("description", "")
        if "回环" in desc or "loopback" in desc.lower():
            continue  # these open a blocking human page (create/list full key)
        schema = tool.get("inputSchema") or {}
        if schema.get("required"):
            continue  # cannot be called bare without a validation error
        safe.append(tool)
    return safe


def _gather_all_urls(client):
    """Call every safe tool; collect the union of returned URLs."""
    urls = []
    for tool in _link_tools(client):
        try:
            result = call_tool(client, tool["name"], {})
        except Exception:
            continue
        urls.extend(collect_urls(result))
    return urls


def test_links_domain_allowlist(stdio_client):
    """QA-12: every URL returned by tools is on the official domain allowlist."""
    urls = _gather_all_urls(stdio_client)
    assert urls, "no URLs returned by any tool; cannot verify F2 allowlist"
    bad = []
    for url in urls:
        host = urlparse(url).hostname or ""
        if host in ALLOWED_HOSTS or host in MARKETPLACE_HOSTS:
            continue
        if host in ("127.0.0.1", "localhost") or host == "0.0.0.0":
            # self-hosted loopback MCP endpoint examples are not third-party links
            continue
        bad.append(url)
    assert not bad, f"non-official hosts returned: {bad}"


def test_required_endpoints(stdio_client):
    """QA-13: home / register / login (+ model-pricing & API docs) present."""
    urls = _gather_all_urls(stdio_client)
    joined = "\n".join(urls)
    assert any((urlparse(u).hostname or "").endswith("zixinova.com") for u in urls), (
        "no official zixinova.com link returned at all"
    )
    for label, fragment in REQUIRED_URL_FRAGMENTS.items():
        assert any(fragment in u for u in urls), f"missing official {label} link ({fragment})"
    # model/pricing and API docs pages: at least two more distinct official URLs
    official = {u for u in urls if (urlparse(u).hostname or "") in ALLOWED_HOSTS}
    assert len(official) >= 4, (
        f"expected >=4 distinct official URLs (home/register/login/model-pricing/api-docs), got: {sorted(official)}"
    )


def test_marketplace_links_secondary(stdio_client):
    """QA-14: any marketplace link is accompanied by an official link in the same tool output."""
    found_marketplace = False
    for tool in _link_tools(stdio_client):
        try:
            result = call_tool(stdio_client, tool["name"], {})
        except Exception:
            continue
        urls = collect_urls(result)
        hosts = {(urlparse(u).hostname or "") for u in urls}
        if hosts & MARKETPLACE_HOSTS:
            found_marketplace = True
            assert hosts & ALLOWED_HOSTS, (
                f"tool {tool['name']} returns marketplace links without an official link: {urls}"
            )
    if not found_marketplace:
        pytest.skip(
            "no marketplace links exposed by tools (allowed: market pages are install-only "
            "material; verified statically in docs/marketplace)"
        )
