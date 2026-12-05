"""The `status/*` and `owner/*` workflow labels that the package declares are the Status and Owner
values of the code (#4652, ADR 0042)."""

from __future__ import annotations

from pathlib import Path

from devops_cli.config.constants import (
    CONST_ROADMAP_OWNER_VALUES,
    CONST_ROADMAP_STATUS_VALUES,
)
from devops_cli.roadmap.stores.store import (
    ItemField,
    field_label,
)
from devops_cli.roadmap.workflow_labels import WORKFLOW_LABELS

LABEL_FAMILIES = ("status/", "owner/")
_WORKFLOW_DOC = Path(__file__).resolve().parents[2] / "docs" / "ROADMAP_WORKFLOW.md"


def _code_labels() -> set[str]:
    """The Status and Owner labels that the code gives."""
    return {
        *(field_label(ItemField.STATUS, value) for value in CONST_ROADMAP_STATUS_VALUES),
        *(field_label(ItemField.OWNER, value) for value in CONST_ROADMAP_OWNER_VALUES),
    }


def _declared_labels() -> set[str]:
    """The Status and Owner workflow labels that the package declares."""
    return {spec.name for spec in WORKFLOW_LABELS if spec.name.startswith(LABEL_FAMILIES)}


def test_the_package_declares_the_status_and_owner_values_of_the_code() -> None:
    assert _declared_labels() == _code_labels()


def test_workflow_doc_states_staged_rule_draft_route_and_g1_effort_limit() -> None:
    """`docs/ROADMAP_WORKFLOW.md` states the Staged rule, the draft route, and the G1 limit
    to plans outside the effort pass (#5505)."""
    text = _WORKFLOW_DOC.read_text(encoding="utf-8")
    assert "## The Staged rule" in text
    assert "due_jobs" in text
    assert "roadmap.implement.effort" in text
    assert "## The draft route" in text
    assert "watch.cycles" in text
    assert "convertPullRequestToDraft" in text
    assert "outside the effort pass" in text
