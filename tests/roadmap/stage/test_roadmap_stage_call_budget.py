"""`devops roadmap stage`: the call budget of a review prompt and the text of a schema failure."""

from __future__ import annotations

from devops_cli.ai.client.models import StructuredOutputValidationError
from devops_cli.ai.schema_reflection import ViolationText
from devops_cli.config.constants import CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN
from devops_cli.config.settings import RoadmapStageConfig
from devops_cli.roadmap.stage.stage import violation_summary
from devops_cli.roadmap.stage.stage_verify import with_call_budget


def test_the_call_budget_fills_each_placeholder_of_the_prompt() -> None:
    stage = RoadmapStageConfig(
        review_calls_advised=7,
        review_calls_notice=9,
        verify_repair_rounds=1,
        verify_repair_rounds_ceiling=2,
    )
    prompt = "{{review_calls_advised}}/{{review_calls_notice}}/{{verify_repair_rounds}}/{{verify_repair_rounds_ceiling}}"

    assert with_call_budget(prompt, stage) == "7/9/1/2"


def test_the_call_budget_reads_the_settings_when_none_is_given() -> None:
    prompt = "{{review_calls_advised}}"

    assert "{{" not in with_call_budget(prompt)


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
