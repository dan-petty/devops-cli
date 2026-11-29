"""Invariant tests enforcing a single owner for the pull request life cycle text (#7226)."""

from __future__ import annotations

import re

from tests.support.paths import REPO_ROOT

_SKILL_PATHS = (
    REPO_ROOT / ".agents" / "skills" / "devops-pr-ci" / "SKILL.md",
    REPO_ROOT / ".claude" / "skills" / "devops-pr-ci" / "SKILL.md",
    REPO_ROOT / ".kilocode" / "skills" / "devops-pr-ci" / "SKILL.md",
)

_MAX_PHASE6_LINE_CHARS = 600


def _sdlc_phase6_block(text: str) -> str:
    match = re.search(
        r"^### Phase 6: Pull Request & Release Choreography\n(.*?)(?=\n### Phase 7:|\Z)",
        text,
        flags=re.MULTILINE | re.DOTALL,
    )
    assert match is not None, "docs/SDLC.md missing Phase 6 section"
    return match.group(1)


def test_contributing_owns_pr_lifecycle_with_done_and_final_report_sentences() -> None:
    """`CONTRIBUTING.md` holds the canonical PR life cycle with done and report sentences (#7226)."""
    contributing = (REPO_ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")

    assert "### Pull Request Life Cycle" in contributing
    lowered = contributing.lower()
    assert (
        "a pull request is done when it is ready, `devops pr monitor` exits 0, "
        "and no review thread is open."
    ) in lowered
    assert (
        "the final report gives the pull request number, the check state, "
        "and the open review threads."
    ) in lowered


def test_other_documents_and_skill_copies_link_to_contributing_lifecycle() -> None:
    """`AGENTS.md`, `docs/SDLC.md`, `docs/ROUTINE_TASKS.md`, and `devops-pr-ci` link to
    `CONTRIBUTING.md#pull-request-life-cycle` (#7226)."""
    agents = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    sdlc = (REPO_ROOT / "docs" / "SDLC.md").read_text(encoding="utf-8")
    routine = (REPO_ROOT / "docs" / "ROUTINE_TASKS.md").read_text(encoding="utf-8")

    assert "CONTRIBUTING.md#pull-request-life-cycle" in agents
    assert "CONTRIBUTING.md#pull-request-life-cycle" in sdlc
    assert "CONTRIBUTING.md#pull-request-life-cycle" in routine

    skill_texts = {path.read_text(encoding="utf-8") for path in _SKILL_PATHS}
    assert len(skill_texts) == 1, "All three devops-pr-ci skill copies must match"
    assert "CONTRIBUTING.md#pull-request-life-cycle" in next(iter(skill_texts))


def test_sdlc_removes_cancelled_copilot_gate_and_wraps_long_phase6_lines() -> None:
    """`docs/SDLC.md` removes obsolete Copilot Gate prose and breaks long Phase 6 lines (#7226)."""
    sdlc = (REPO_ROOT / "docs" / "SDLC.md").read_text(encoding="utf-8")
    assert "Post-Ready Copilot Monitoring" not in sdlc
    assert "Copilot Gate" not in sdlc

    phase6 = _sdlc_phase6_block(sdlc)
    overlong = [
        (idx, len(line), line[:60])
        for idx, line in enumerate(phase6.splitlines(), start=1)
        if len(line) > _MAX_PHASE6_LINE_CHARS
    ]
    assert not overlong, f"Phase 6 lines exceed {_MAX_PHASE6_LINE_CHARS} chars: {overlong}"
