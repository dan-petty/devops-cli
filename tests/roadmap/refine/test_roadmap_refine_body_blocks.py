"""`body_blocks` reads the issues that this item blocks under a Dependencies heading (#9557)."""

from __future__ import annotations

import pytest

from devops_cli.roadmap.refine.refine import body_blocks


@pytest.mark.parametrize(
    "sentence",
    [
        "This item blocks #5161.",
        "Blocks #5161.",
        "#5161 needs this item.",
        "#5161 is blocked by this item.",
    ],
)
def test_body_blocks_reads_blocked_issues_under_dependencies(sentence: str) -> None:
    body = f"### Problem\n\nDetails.\n\n### Dependencies\n\n{sentence}\n"
    assert body_blocks(body) == [5161]


@pytest.mark.parametrize(
    "body",
    [
        "### Dependencies\n\nDepends on #5161.\n",
        "### Dependencies\n\nBlocked by #5161.\n",
        "### Dependencies\n\nNone.\n",
        "### Dependencies\n\nThis item blocks other/repo#5161.\n",
        "### Problem\n\nThis item blocks #5161.\n",
    ],
)
def test_body_blocks_ignores_non_blocking_or_external_references(body: str) -> None:
    assert body_blocks(body) == []
