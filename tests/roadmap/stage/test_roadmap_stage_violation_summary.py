"""`devops roadmap stage`: the text of a schema failure."""

from __future__ import annotations

from devops_cli.ai.client.models import StructuredOutputValidationError
from devops_cli.ai.schema_reflection import ViolationText
from devops_cli.config.constants import CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN
from devops_cli.roadmap.stage.stage import violation_summary


def test_a_schema_failure_names_the_count_the_stop_reason_and_the_first_violations() -> None:
    texts = tuple(
        ViolationText(loc=f"field{n}", type="missing", message="needed")
        for n in range(CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN + 2)
    )
    exc = StructuredOutputValidationError(
        "no valid answer", violations=len(texts), violation_texts=texts, stop_reason="validation"
    )

    summary = violation_summary(exc)

    assert f"{len(texts)} schema violation(s)" in summary
    assert "Stop reason: validation." in summary
    assert "field0 (missing): needed" in summary
    assert f"field{CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN}" not in summary


def test_a_schema_failure_without_a_reason_or_texts_names_only_the_count() -> None:
    exc = StructuredOutputValidationError("no valid answer", violations=0)

    assert violation_summary(exc) == "0 schema violation(s)"
