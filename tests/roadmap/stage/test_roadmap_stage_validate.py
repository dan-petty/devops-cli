"""`devops roadmap stage`: `validate_change` is the one check of the shape of a plan (#8039).

The tests run the real `openspec` on a change in a scratch directory. No gate of this repository
stands between the plan and OpenSpec: a plan that `openspec validate --strict` accepts passes, and
a plan that it refuses gives its reason.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from devops_cli.openspec.tool import isolated_openspec
from devops_cli.roadmap.stage.stage_validate import validate_change

if TYPE_CHECKING:
    from pathlib import Path

CHANGE = "1-keep-comments"
ROOT = f"openspec/changes/{CHANGE}"
SCENARIO = (
    "\n#### Scenario: The last comment\n"
    "- **WHEN** a thread has two comments\n"
    "- **THEN** both comments are kept\n"
)


def _plan(requirement: str, *, scenario: bool = True) -> dict[str, str]:
    """The files of a plan with one added requirement, and `make test` as the verification."""
    return {
        f"{ROOT}/.openspec.yaml": "schema: spec-driven\ncreated: 2026-12-04\n",
        f"{ROOT}/proposal.md": (
            "# Proposal\n\n## Why\n\nThe job drops a comment.\n\n## What Changes\n\n"
            "- Keep the comment.\n\n## Capabilities\n\n### New Capabilities\n\n"
            "- `comment-thread`: keeps comments\n\n## Impact\n\n- Code: `src/sample.py`\n"
        ),
        f"{ROOT}/tasks.md": (
            "# Tasks\n\n## 1. Keep the comment\n\n- [ ] 1.1 Keep the comment\n"
            "  - Verification: `$ make test`\n"
        ),
        f"{ROOT}/specs/comment-thread/spec.md": (
            "## ADDED Requirements\n\n### Requirement: The job keeps every comment\n"
            f"{requirement}\n{SCENARIO if scenario else ''}"
        ),
    }


def _validate(source: Path, files: dict[str, str]) -> str | None:
    with isolated_openspec() as tool:
        return validate_change(tool, source, CHANGE, files)


@pytest.mark.openspec_contract
def test_a_change_with_a_delta_and_make_test_verification_passes(tmp_path: Path) -> None:
    files = _plan("The job SHALL keep every comment of a thread.")

    assert _validate(tmp_path, files) is None


@pytest.mark.openspec_contract
def test_a_change_with_a_long_requirement_gives_the_problem_of_openspec(tmp_path: Path) -> None:
    files = _plan("The job SHALL keep every comment of a thread. " + "It keeps one more. " * 40)

    problem = _validate(tmp_path, files)

    assert problem is not None
    assert "Requirement text is very long" in problem


@pytest.mark.openspec_contract
def test_a_change_with_a_requirement_with_no_scenario_gives_the_problem_of_openspec(
    tmp_path: Path,
) -> None:
    files = _plan("The job SHALL keep every comment of a thread.", scenario=False)

    problem = _validate(tmp_path, files)

    assert problem is not None
    assert "must include at least one scenario" in problem


@pytest.mark.openspec_contract
def test_a_modified_delta_gets_the_base_spec_of_the_checkout(tmp_path: Path) -> None:
    base = tmp_path / "openspec/specs/comment-thread/spec.md"
    base.parent.mkdir(parents=True)
    base.write_text(
        "# comment-thread Specification\n\n## Purpose\n\nThe job keeps the comments of a thread.\n\n"
        "## Requirements\n\n### Requirement: The job keeps every comment\n"
        "The job SHALL keep every comment of a thread.\n"
        f"{SCENARIO}",
        encoding="utf-8",
    )
    files = _plan("The job SHALL keep every comment of a thread, in order.")
    delta = f"{ROOT}/specs/comment-thread/spec.md"
    files[delta] = files[delta].replace("## ADDED", "## MODIFIED")

    assert _validate(tmp_path, files) is None
    assert "target spec does not exist" in (_validate(tmp_path / "empty", files) or "")
