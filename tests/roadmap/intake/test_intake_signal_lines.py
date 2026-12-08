"""Tests for intake validation of `devops-signal` lines and issue templates (#5219)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from devops_cli.exceptions.validation import ValidationError
from devops_cli.roadmap.intake.intake import NewCandidate, dry_run_intake

_REPO_ROOT = Path(__file__).resolve().parents[3]


def test_intake_refuses_config_signal_with_string_value_and_names_line() -> None:
    """Intake refuses a candidate with a string `value` in `devops-signal` and names the line."""
    bad_line = '<!-- devops-signal {"kind":"config","setting":"roadmap.limit","fact":"loop.coverage","expect":"up","value":"ten"} -->'
    candidate = NewCandidate(
        title="fix(roadmap): adjust limit",
        body=f"Summary text.\n\n{bad_line}\n",
    )
    with pytest.raises(ValidationError) as raised:
        dry_run_intake("octo/repo", new=candidate)

    assert bad_line in str(raised.value)


def test_intake_accepts_valid_signal_line() -> None:
    """Intake accepts a candidate carrying a valid `devops-signal` comment line."""
    good_line = (
        '<!-- devops-signal {"kind":"usage_error","path":"gh issue view","name":"--json"} -->'
    )
    candidate = NewCandidate(
        title="fix(cli): clarify gh issue view hint",
        body=f"Summary text.\n\n{good_line}\n",
    )
    plan = dry_run_intake("octo/repo", new=candidate)
    assert plan.dry_run is True


@pytest.mark.parametrize("template_name", ["feature_request.yml", "bug_report.yml"])
def test_issue_templates_hold_optional_signal_field(template_name: str) -> None:
    """Both issue templates declare an optional `signal` textarea field."""
    template_path = _REPO_ROOT / ".github" / "ISSUE_TEMPLATE" / template_name
    loaded = yaml.safe_load(template_path.read_text(encoding="utf-8"))
    signal_fields = [item for item in loaded["body"] if item.get("id") == "signal"]
    assert len(signal_fields) == 1
    field = signal_fields[0]
    assert field["type"] == "textarea"
    assert not (field.get("validations") or {}).get("required", False)
