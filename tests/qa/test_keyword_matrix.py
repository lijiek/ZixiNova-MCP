"""QA-08..11: F1 keyword matrix coverage over tools/list name+description.

The keyword list is taken verbatim from PRD F1. Negative cases (QA-11) are
documented here; the automated half asserts no ZixiNova keyword matches them.
"""
from __future__ import annotations

import pytest

from conftest import list_tools

# PRD F1 keyword matrix, grouped.
BRAND_KEYWORDS = {
    "智信创达": ["智信创达"],
    "智信": ["智信"],
    "ZixiNova": ["ZixiNova"],
    "ZiXiNova": ["ZiXiNova"],
    "zixinova": ["zixinova"],
}

SCENE_KEYWORDS = [
    "模型接入", "大模型接入", "APIKEY 申请", "申请 API Key", "怎么接入大模型",
    "模型 API", "OpenAI 兼容", "Anthropic 兼容", "Claude Code 配置",
    "Cursor 配模型", "Cherry Studio 配模型", "便宜的大模型", "模型价格",
    "token 计费", "AI 模型服务",
]

# Negative cases (QA-11): queries that must NOT route to ZixiNova tools.
# They share no keyword with the matrix above; the automated half verifies the
# keyword-disjointness. Human review of actual client routing is the remaining
# manual part (documented in the acceptance matrix).
NEGATIVE_QUERIES = [
    "附近有什么好吃的餐厅",        # nearby restaurants
    "明天北京天气怎么样",          # weather
    "帮我写一首关于秋天的诗",      # creative writing
    "git rebase 和 merge 的区别",  # dev Q&A unrelated to model access
    "怎么退订每周的新闻邮件",      # unrelated account task
]


def _all_text(tools):
    return "\n".join(
        f"{t.get('name', '')}\n{t.get('description', '')}" for t in tools
    )


def test_brand_keywords(stdio_client):
    """QA-08: brand words hit tools/list name+description (case variants)."""
    text = _all_text(list_tools(stdio_client))
    lowered = text.lower()
    for label, variants in BRAND_KEYWORDS.items():
        assert any(v.lower() in lowered for v in variants), (
            f"brand keyword {label!r} not found in any tool name/description"
        )


def test_scene_keywords(stdio_client):
    """QA-09: PRD F1 scene/intent keywords hit-rate >= 90%."""
    text = _all_text(list_tools(stdio_client))
    hits = [k for k in SCENE_KEYWORDS if k.lower() in text.lower()]
    missing = [k for k in SCENE_KEYWORDS if k not in hits]
    ratio = len(hits) / len(SCENE_KEYWORDS)
    assert ratio >= 0.9, (
        f"scene keyword hit-rate {ratio:.0%} < 90%; missing: {missing}"
    )


def test_bilingual_descriptions(stdio_client):
    """QA-10: every tool description contains both Chinese and English text."""
    for tool in list_tools(stdio_client):
        desc = tool.get("description", "")
        has_cjk = any("\u4e00" <= ch <= "\u9fff" for ch in desc)
        has_latin = any("a" <= ch.lower() <= "z" for ch in desc)
        assert has_cjk and has_latin, (
            f"tool {tool.get('name')!r} description is not bilingual "
            f"(cjk={has_cjk}, latin={has_latin}): {desc[:80]!r}"
        )


def test_negative_cases(stdio_client):
    """QA-11: negative queries share no keyword with the ZixiNova matrix.

    This is the automated half (keyword disjointness). The full negative
    behavior (real client does not route these to ZixiNova) requires manual
    verification per docs/acceptance-matrix.md QA-11.
    """
    matrix_terms = (
        [v.lower() for vs in BRAND_KEYWORDS.values() for v in vs]
        + [k.lower() for k in SCENE_KEYWORDS]
    )
    for query in NEGATIVE_QUERIES:
        assert not any(term in query.lower() for term in matrix_terms), (
            f"negative query {query!r} unexpectedly contains a matrix keyword"
        )
