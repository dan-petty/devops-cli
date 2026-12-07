"""Shared refine test harness defaults (#8934)."""

from __future__ import annotations

import json
from typing import Any

import pytest


def _is_refine_review_prompt(prompt: str) -> bool:
    try:
        doc: Any = json.loads(prompt)
    except ValueError:
        return False
    return isinstance(doc, dict) and "plan" in doc and "body" in doc


@pytest.fixture(autouse=True)
def _default_refine_review_approval(request: pytest.FixtureRequest) -> None:
    """Approve `refine_judge` by default when `model_fake` has no queued/routed review answer."""
    if "model_fake" in request.fixturenames:
        from devops_cli.roadmap.stage.stage_verify import Verification

        fake = request.getfixturevalue("model_fake")
        fallback = getattr(fake, "fallback_route", None)
        if callable(fallback):
            fallback(_is_refine_review_prompt, Verification(findings=[]))
