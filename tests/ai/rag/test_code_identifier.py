"""Unit tests for code identifier detection in RAG queries (#9901)."""

from __future__ import annotations

import pytest

from devops_cli.ai.rag.identifiers import find_code_identifier


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("exact_identifier", "exact_identifier"),
        ("SearchReranker", "SearchReranker"),
        ("qdrant.bm25", "qdrant.bm25"),
        ("where is exact_identifier used", "exact_identifier"),
        ("how does SearchReranker rank results", "SearchReranker"),
        ("check qdrant.bm25 config", "qdrant.bm25"),
        ("compare SearchReranker with exact_identifier", "SearchReranker"),
        ("exact_identifier before qdrant.bm25", "exact_identifier"),
    ],
)
def test_find_code_identifier_detects_first_identifier(query: str, expected: str) -> None:
    """Tokens with `_`, inner `.`, or camelCase transitions are detected in query order."""
    assert find_code_identifier(query) == expected


@pytest.mark.parametrize(
    "query",
    [
        "retrieval",
        "eval",
        "retrieval.",
        "how does the roadmap service pick due jobs",
        "find the retry helper.",
        "",
        "   ",
    ],
)
def test_find_code_identifier_returns_none_for_prose(query: str) -> None:
    """Plain prose words and trailing sentence dots are not code identifiers."""
    assert find_code_identifier(query) is None
