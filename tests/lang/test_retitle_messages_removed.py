"""Verify removed `devops roadmap retitle` message entries stay absent (#9251)."""

from __future__ import annotations

from devops_cli.lang import MESSAGES
from tests.support.paths import REPO_ROOT

REMOVED_RETITLE_MESSAGES = (
    "retitle_comment_changed",
    "retitle_comment_skipped",
    "retitle_comment_type_changed",
    "retitle_comment_type_skipped",
    "retitle_source_title",
    "retitle_source_plan",
    "retitle_source_model",
    "retitle_reason_changed",
    "retitle_reason_type_unknown",
)


def test_removed_retitle_messages_are_absent_from_catalog() -> None:
    """None of the nine removed retitle message entries exist on `MESSAGES.roadmap` or in source."""
    source = (REPO_ROOT / "src" / "devops_cli" / "lang" / "en" / "messages.py").read_text(
        encoding="utf-8"
    )
    for name in REMOVED_RETITLE_MESSAGES:
        assert not hasattr(MESSAGES.roadmap, name), f"{name} still exists on MESSAGES.roadmap"
        assert name not in source, f"{name} still appears in messages.py"
