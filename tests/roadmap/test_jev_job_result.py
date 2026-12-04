"""Tests for `jev` job result lines emitted by decision points and `ask_jev` (#5171)."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx2
import pytest
from pydantic_ai.exceptions import ModelAPIError
from pydantic_ai.models.decision import NoulQuestion

from devops_cli.ai.jev_ask import ask_jev
from devops_cli.ai.jev_ask_models import JevAskKind
from devops_cli.config.constants import CONST_AI_JEV_MODEL
from devops_cli.config.settings import Settings
from devops_cli.exceptions.ai import ModelGatewayUnreachableError
from devops_cli.models.prometheus import PrometheusQueryResult
from devops_cli.roadmap.decision_point import DecisionPoint, Mode, Resolver, ResolverChain
from devops_cli.roadmap.decision_step import Band
from devops_cli.roadmap.job_grade_report import (
    GradeQueryKind,
    GradeWindow,
    build_grade_report,
    plan_grade_queries,
    render_grade_report,
)
from devops_cli.roadmap.job_result import (
    FIRST_PASS,
    FIRST_PASS_LIMITS,
    SUCCESS_RESULTS,
    CountLimit,
    JevResult,
    RoadmapJob,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.keyring import FakeKeyring
from tests.support.roadmap_job_grades import LOKI_URL
from tests.support.roadmap_job_result import result_fields, result_lines

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.support.fakes.jev import JevFake


def _cuts(directory: Path) -> Path:
    path = directory / "cuts.json"
    path.write_text(
        json.dumps(
            {
                "step": "alternatives.reply_fixable",
                "model": CONST_AI_JEV_MODEL,
                "fitted": "2026-11-10",
                "cases": 40,
                "cuts": {
                    "a": {"continue_below": 0.3, "flag_at": 0.8},
                },
                "report": {"other_half": {"skip_rate": 0.1}},
            }
        ),
        encoding="utf-8",
    )
    return path


def _point(cuts: Path) -> DecisionPoint[dict[str, Any]]:
    return DecisionPoint(
        name="alternatives.reply_fixable",
        questions={"a": NoulQuestion(instructions="Needs verify?")},
        evidence=lambda item: dict(item),
        bands={Band.CONTINUE: "ok", Band.REVIEW: "check", Band.FLAG: "stop"},
        cuts=cuts,
    )


def _chain(directory: Path, jev: JevFake, *, model: Any = None) -> ResolverChain[dict[str, Any]]:
    return ResolverChain(
        _point(_cuts(directory)),
        Mode.ON,
        model_name=CONST_AI_JEV_MODEL,
        model=model or jev.model,
        settings=Settings(),
    )


def test_jev_job_registered_in_first_pass_tables() -> None:
    """`RoadmapJob.JEV` defines `decided` success and `retries <= 0` in both first-pass maps."""
    assert SUCCESS_RESULTS[RoadmapJob.JEV] == frozenset({JevResult.DECIDED})
    assert FIRST_PASS[RoadmapJob.JEV] == (CountLimit("retries", 0),)
    assert FIRST_PASS_LIMITS[RoadmapJob.JEV] == (CountLimit("retries", 0),)


def test_decided_decision_point_logs_jev_result_line(
    tmp_path: Path, jev: JevFake, caplog: pytest.LogCaptureFixture
) -> None:
    """Valid Jev answer logs `job=jev result=decided first_pass=true` with band answer."""
    jev.picks = {"a": 0.1}

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        record = _chain(tmp_path, jev).decide({"text": "diff"}, subject=5171)

    (fields,) = result_fields(caplog)
    assert record.band is Band.CONTINUE
    assert fields == {
        "job": "jev",
        "repo": "none",
        "item": "#5171",
        "result": "decided",
        "success": "true",
        "class": "none",
        "infra": "false",
        "first_pass": "true",
        "retries": "0",
        "point": "alternatives.reply_fixable",
        "answer": "continue",
        "pipeline": "1",
        "unit": "-",
    }

    async_dir = tmp_path / "async"
    async_dir.mkdir()
    caplog.clear()

    async def _run_async() -> object:
        try:
            return await _chain(async_dir, jev, model=jev.over_loopback()).adecide(
                {"text": "diff"}, subject=5171
            )
        finally:
            await jev.aclose_clients()

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        async_rec = asyncio.run(_run_async())
    assert async_rec.band is Band.CONTINUE
    assert result_fields(caplog)[0]["result"] == "decided"


@pytest.mark.parametrize(
    ("error", "expected_class", "expected_infra"),
    [
        (TimeoutError("timed out"), "timeout", "false"),
        (ModelAPIError("gemini", "upstream 502"), "provider", "true"),
    ],
)
def test_failed_decision_point_logs_failed_open_and_falls_back(
    tmp_path: Path,
    jev: JevFake,
    caplog: pytest.LogCaptureFixture,
    error: BaseException,
    expected_class: str,
    expected_infra: str,
) -> None:
    """Timeout or provider failure writes `failed_open` with matching class and returns fallback."""

    from pydantic_ai.models.decision import DecisionModel

    class _ExplodingModel(DecisionModel[Any]):
        @property
        def model_name(self) -> str:
            return CONST_AI_JEV_MODEL

        @property
        def system(self) -> str:
            return "system-one"

        @property
        def base_url(self) -> str:
            return "http://example.com:4000/v1"

        async def decide(self, *args: Any, **kwargs: Any) -> Any:
            raise error

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        record = _chain(tmp_path, jev, model=_ExplodingModel()).decide(
            {"text": "diff"}, subject=5171
        )
        async_dir = tmp_path / "async"
        async_dir.mkdir()
        async_rec = asyncio.run(
            _chain(async_dir, jev, model=_ExplodingModel()).adecide({"text": "diff"}, subject=5171)
        )

    sync_fields, async_fields = result_fields(caplog)
    assert record.resolver is Resolver.FALLBACK
    assert async_rec.resolver is Resolver.FALLBACK
    for fields in (sync_fields, async_fields):
        assert fields["job"] == "jev"
        assert fields["result"] == "failed_open"
        assert fields["class"] == expected_class
        assert fields["infra"] == expected_infra
        assert fields["answer"] == "none"
        assert fields["success"] == "false"
        assert fields["first_pass"] == "false"


def test_missing_answer_logs_parser_failure_class(
    tmp_path: Path, jev: JevFake, caplog: pytest.LogCaptureFixture
) -> None:
    """A reply omitting the question band logs `result=failed_open class=parser`."""

    from pydantic_ai.models.decision import DecisionModel

    class _EmptyReplyModel(DecisionModel[Any]):
        @property
        def model_name(self) -> str:
            return CONST_AI_JEV_MODEL

        @property
        def system(self) -> str:
            return "system-one"

        @property
        def base_url(self) -> str:
            return "http://example.com:4000/v1"

        async def decide(self, *args: Any, **kwargs: Any) -> Any:
            from pydantic_ai.models.decision import DecisionResponse
            from pydantic_ai.usage import RequestUsage

            return DecisionResponse(answers={}, usage=RequestUsage(), model_name=CONST_AI_JEV_MODEL)

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        record = _chain(tmp_path, jev, model=_EmptyReplyModel()).decide(
            {"text": "diff"}, subject=5171
        )

    (fields,) = result_fields(caplog)
    assert record.resolver is Resolver.FALLBACK
    assert (fields["result"], fields["class"], fields["answer"]) == (
        "failed_open",
        "parser",
        "none",
    )


def test_ask_jev_logs_option_label_without_question_text(
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
    web: WebFake,
    clock: ClockFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`ask_jev` emits one `jev` line carrying only the closed option label and no question text."""
    config(ai={"provider": "gateway", "gateway_url": "http://127.0.0.1:4000/v1"})
    keyring_store.set_password("devops-cli", "ai_api_key", "gateway-key")
    web.respond(
        "POST",
        "http://127.0.0.1:4000/v1/systemone",
        200,
        {
            "model": CONST_AI_JEV_MODEL,
            "answers": {
                "answer": {
                    "type": "choice",
                    "choice": "review",
                    "probabilities": {"review": 0.9, "skip": 0.1},
                    "confidence": 0.88,
                }
            },
            "usage": {"input_tokens": 12, "output_tokens": 2},
        },
    )

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        ans = ask_jev(
            JevAskKind.CHOICE,
            "private question text that must never appear",
            context="Diff touches PR status checks.",
            options=["review=Run human review", "skip=Skip check"],
        )

    assert ans.answer == "review"
    (line,) = result_lines(caplog)
    (fields,) = result_fields(caplog)
    assert "private question text" not in line
    assert "Run human review" not in line
    assert (
        fields["job"],
        fields["point"],
        fields["item"],
        fields["repo"],
        fields["result"],
        fields["first_pass"],
        fields["answer"],
    ) == ("jev", "ask-jev", "none", "none", "decided", "true", "review")

    # Connection failure from transport writes failed_open class=provider
    web.fail("http://127.0.0.1:4000/v1/systemone", httpx2.ConnectError("Connection refused"))
    caplog.clear()
    with (
        caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"),
        pytest.raises(ModelGatewayUnreachableError, match="did not answer") as exc_info,
    ):
        ask_jev(JevAskKind.NOUL, "Should we run?", context="Checks completed.")
    assert exc_info.value.error_code == "MODEL_GATEWAY_UNREACHABLE"
    assert (result_fields(caplog)[0]["result"], result_fields(caplog)[0]["class"]) == (
        "failed_open",
        "provider",
    )


def _vector(items: list[tuple[dict[str, str], int]]) -> PrometheusQueryResult:
    return PrometheusQueryResult.model_validate(
        {
            "status": "success",
            "data": {
                "resultType": "vector",
                "result": [{"metric": metric, "value": [0, str(val)]} for metric, val in items],
            },
        }
    )


def test_grade_report_includes_jev_row() -> None:
    """`build_grade_report` renders a `jev` row with grade `too few` for one `jev` attempt."""
    planned = plan_grade_queries(GradeWindow.D7)
    answers: dict[str, PrometheusQueryResult] = {}
    for query in planned:
        if query.kind is GradeQueryKind.COUNTS and query.window is GradeWindow.D7:
            answers[query.key] = _vector(
                [
                    (
                        {
                            "roadmap_job": RoadmapJob.JEV.value,
                            "repo": "none",
                            "version": "0.1.0",
                            "success": "true",
                            "infra": "false",
                        },
                        1,
                    )
                ]
            )
        elif query.kind is GradeQueryKind.FIRST_PASSES and query.window is GradeWindow.D7:
            answers[query.key] = _vector(
                [
                    (
                        {"roadmap_job": RoadmapJob.JEV.value, "repo": "none", "retries": "0"},
                        1,
                    )
                ]
            )
        else:
            answers[query.key] = _vector([])

    report = build_grade_report(GradeWindow.D7, None, LOKI_URL, answers)
    jev_rows = [row for row in report.workflows if row.job == RoadmapJob.JEV.value]
    assert len(jev_rows) == 1
    assert jev_rows[0].measure.grade.value == "too few"
    rendered = render_grade_report(report)
    assert "jev" in rendered
    assert "too few" in rendered
