"""Tests that the review manuals of the knowledge base give current commands and settings."""

from __future__ import annotations

import re

import pytest

from devops_cli.ai.kb import get_knowledge_base_dir


@pytest.mark.parametrize(
    "command",
    [
        pytest.param(r"^commonLabels:", id="kustomize-common-labels"),
        pytest.param(r"helm upgrade(?:[^`\n]|\\\n)*--atomic", id="helm-atomic"),
        pytest.param(r"\bkubelinter lint", id="kubelinter-program"),
        pytest.param(r"detect-helm -A", id="pluto-all-namespaces"),
    ],
)
def test_no_manual_gives_an_old_command(command: str) -> None:
    """No manual of the knowledge base gives a command or a field that its tool dropped."""
    root = get_knowledge_base_dir()

    hits = [
        f"{path.relative_to(root)}:{text.count('\n', 0, match.start()) + 1}"
        for path in sorted(root.rglob("*.md"))
        for text in [path.read_text("utf-8")]
        for match in re.finditer(command, text, re.MULTILINE)
    ]
    assert hits == []
