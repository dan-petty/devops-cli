"""Verify `docs/SELF_IMPROVEMENT.md` documents the `devops-study` marker and writer rule (#5222)."""

from __future__ import annotations

from tests.support.paths import REPO_ROOT


def test_self_improvement_doc_names_study_line_fields_and_writer_rule() -> None:
    """`docs/SELF_IMPROVEMENT.md` names `devops-study`, its four fields, and the writer agent rule."""
    text = (REPO_ROOT / "docs/SELF_IMPROVEMENT.md").read_text(encoding="utf-8")
    lower = text.lower()

    assert "devops-study" in text
    for field_name in ('"v"', '"date"', '"topic"', '"decision"'):
        assert field_name in text
    assert "agent that files or changes an issue" in lower
