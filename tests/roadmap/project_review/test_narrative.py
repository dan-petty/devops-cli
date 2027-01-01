"""Tests for model-written project review narrative (#4726)."""

from __future__ import annotations

import contextlib
import json
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx2
import pytest
from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelHTTPError, ModelTimeoutError, UserError
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from devops_cli.config.defaults import (
    DEFAULT_PROJECT_REVIEW_JOB_DEADLINE_SECONDS,
    DEFAULT_PROJECT_REVIEW_NARRATIVE_MAX_COST_USD,
)
from devops_cli.config.settings import load_settings
from devops_cli.roadmap.project_review.data import (
    Collection,
    Fact,
    FactStatus,
    IncidentActionItem,
    IncidentImpact,
    IncidentSection,
    QueriedNumber,
    ReviewData,
    ReviewWindow,
    SloRow,
    SreReview,
    WindowKind,
)
from devops_cli.roadmap.project_review.narrative import (
    effective_narrative_timeout,
    generate_review_narrative,
)
from devops_cli.roadmap.project_review.page import render_review_page
from devops_cli.telemetry.instruments import PROJECT_REVIEW_NARRATIVE_TOTAL
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.llm_stream_fakes import serve_llm
from tests.support.paths import FIXTURES

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

_NOW = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
_START = _NOW - timedelta(days=7)
_GATEWAY_URL = "http://example.com:4000/v1"


def _fact(
    fact_id: str,
    value: Any,
    *,
    section: str = "delivery",
    unit: str = "count",
    n: int | None = 1,
    source: str = "listing",
) -> Fact:
    return Fact(
        id=fact_id,
        section=section,
        value=value,
        unit=unit,
        n=n,
        source=source,
        query="fixture",
        definition=f"Fixture fact {fact_id}",
        read_at=_NOW,
        status=FactStatus.OK,
    )


def _sample_data(
    *, with_incident: bool = False, extra_facts: list[Fact] | None = None
) -> ReviewData:
    window = ReviewWindow(
        kind=WindowKind.VERSION,
        id="v0.111.0..v0.112.1",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=_START,
        end=_NOW,
        previous_id="v0.110.0..v0.111.0",
    )
    facts = [
        _fact(
            "functional.change",
            [
                "feat(ai): label gateway spend by repository (#4578)",
                "feat(roadmap): HTML review page (#4720)",
            ],
            section="changes",
            unit="changes",
            n=2,
            source="functional",
        ),
        _fact("listing.merged_prs", 12, section="delivery", unit="prs", n=12, source="listing"),
        *(extra_facts or []),
    ]
    sre: SreReview | None = None
    if with_incident:
        sre = SreReview(
            slos=[
                SloRow(
                    slo="roadmap-service/availability",
                    service="roadmap-service",
                    name="availability",
                    sli_definition="good/total",
                    objective=0.99,
                    events=QueriedNumber(value=100, query="q1"),
                    bad_events=QueriedNumber(value=2, query="q2"),
                    sli=QueriedNumber(value=0.98, query="q3"),
                    budget=QueriedNumber(value=1, query="q4"),
                    budget_used=QueriedNumber(value=2.0, query="q5"),
                    budget_left=QueriedNumber(value=0.0, query="q6"),
                    status="breached",
                )
            ],
            incident=IncidentSection(
                summary="Burn rate exceeded on roadmap-service (#4999).",
                triggers=["burn_rate"],
                impact=IncidentImpact(slo="roadmap-service/availability"),
                root_cause="Transient upstream rate limit.",
                action_items=[
                    IncidentActionItem(
                        item="Adjust retry jitter",
                        type="mitigate",
                        owner_role="sre",
                        issue="#4999",
                        state="open",
                    )
                ],
            ),
        )
    return ReviewData(
        repo="dan-petty/devops-cli",
        window=window,
        facts=facts,
        collection=Collection(reads={"listing": 1}, seconds=0.5),
        sre=sre,
    )


def _tool_reply(statements: list[dict[str, Any]], info: AgentInfo) -> ModelResponse:
    tool_name = info.output_tools[0].name
    return ModelResponse(parts=[ToolCallPart(tool_name=tool_name, args={"response": statements})])


def _data_with_functional_changes(count: int) -> ReviewData:
    """Return fixture review data with `count` functional change entries."""
    data = _sample_data()
    others = [fact for fact in data.facts if fact.id != "functional.change"]
    if count == 0:
        fc = _fact(
            "functional.change", [], section="changes", unit="changes", n=None, source="functional"
        ).model_copy(update={"status": FactStatus.SKIPPED})
    else:
        fc = _fact(
            "functional.change",
            [f"feat(scope): functional change {index}" for index in range(count)],
            section="changes",
            unit="changes",
            n=count,
            source="functional",
        )
    return data.model_copy(update={"facts": [fc, *others]})


def _visible_text(html_text: str) -> str:
    """Return the text of the page outside `<script>` blocks."""
    from html.parser import HTMLParser

    class _Extractor(HTMLParser):
        def __init__(self) -> None:
            super().__init__()
            self._in_script = False
            self.parts: list[str] = []

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            if tag.lower() == "script":
                self._in_script = True

        def handle_endtag(self, tag: str) -> None:
            if tag.lower() == "script":
                self._in_script = False

        def handle_data(self, data: str) -> None:
            if not self._in_script:
                self.parts.append(data)

    extractor = _Extractor()
    extractor.feed(html_text)
    return "".join(extractor.parts)


def test_valid_statements_render_fact_numbers_label_and_count_model(otlp: FakeCollector) -> None:
    calls: list[str] = []

    def handler(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        prompt_text = str(messages)
        calls.append(prompt_text)
        if '"call": "functional_change"' in prompt_text or "functional_change" in prompt_text:
            return _tool_reply(
                [
                    {
                        "text": "The window shipped functional capabilities for gateway spend and review pages.",
                        "fact_ids": ["functional.change"],
                        "issue_refs": [4578, 4720],
                    }
                ],
                info,
            )
        return _tool_reply(
            [
                {
                    "text": "Merged pull requests remained steady across the release window.",
                    "fact_ids": ["listing.merged_prs"],
                    "issue_refs": [4578],
                }
            ],
            info,
        )

    narrative = generate_review_narrative(
        _sample_data(),
        model=FunctionModel(handler, model_name="deepseek/deepseek-chat"),
    )

    assert (narrative.result, len(narrative.paragraphs), len(calls)) == ("model", 2, 2)
    lead = narrative.paragraphs[1]
    assert "model-written" not in lead.text
    assert "deepseek/deepseek-chat" not in lead.text
    assert lead.model_name == "deepseek/deepseek-chat"
    assert "12" in lead.text
    assert "4578" in lead.text
    assert otlp.points(PROJECT_REVIEW_NARRATIVE_TOTAL.name) == [({"result": "model"}, 1.0)]

    data_with_narrative = _sample_data().model_copy(update={"narrative": narrative})
    html = render_review_page(data_with_narrative)
    assert "model-written" not in html
    assert "<h2>Overview</h2>" in html
    assert "<h2>Functional changes</h2>" in html
    assert "Merged pull requests remained steady" in html
    assert 'class="narrative-list"' in html
    assert (
        '<span class="narrative-ref text-xs text-muted">[listing.merged_prs: 12; issues: #4578]</span>'
        in html
    )


@pytest.mark.parametrize(
    "bad_statement",
    [
        {
            "text": "Merged 7 pull requests this week.",
            "fact_ids": ["listing.merged_prs"],
            "issue_refs": [],
        },
        {"text": "Missing fact was cited cleanly.", "fact_ids": ["f-9999"], "issue_refs": []},
        {
            "text": "Nonexistent issue was cited.",
            "fact_ids": ["listing.merged_prs"],
            "issue_refs": [999999],
        },
    ],
    ids=["digit-in-text", "unknown-fact-id", "unknown-issue-ref"],
)
def test_validators_refuse_and_retry_once_then_fallback(
    otlp: FakeCollector, bad_statement: dict[str, Any]
) -> None:
    attempts = 0

    def bad_then_fallback(_messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        nonlocal attempts
        attempts += 1
        return _tool_reply([bad_statement], info)

    narrative = generate_review_narrative(
        _sample_data(),
        model=FunctionModel(bad_then_fallback, model_name="deepseek/deepseek-chat"),
    )

    # First call fails twice (attempt 1 + 1 retry) -> falls back cleanly with zero 3rd attempt.
    assert attempts == 2
    assert narrative.result == "fallback"
    assert all(p.source == "fallback" for p in narrative.paragraphs)
    assert all("model-written" not in p.text for p in narrative.paragraphs)
    assert otlp.points(PROJECT_REVIEW_NARRATIVE_TOTAL.name) == [({"result": "fallback"}, 1.0)]


def test_validator_succeeds_after_single_retry(otlp: FakeCollector) -> None:
    call_num = 0

    def retry_then_ok(_messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        nonlocal call_num
        call_num += 1
        if call_num == 1:
            return _tool_reply(
                [
                    {
                        "text": "Contains digit 7.",
                        "fact_ids": ["listing.merged_prs"],
                        "issue_refs": [],
                    }
                ],
                info,
            )
        return _tool_reply(
            [
                {
                    "text": "Validated summary without digits.",
                    "fact_ids": ["listing.merged_prs"],
                    "issue_refs": [4578],
                }
            ],
            info,
        )

    narrative = generate_review_narrative(
        _sample_data(),
        model=FunctionModel(retry_then_ok, model_name="deepseek/deepseek-chat"),
    )

    # Functional call used 2 attempts (1 failure + 1 retry), lead call used 1 attempt -> 3 total.
    assert (narrative.result, call_num) == ("model", 3)
    assert otlp.points(PROJECT_REVIEW_NARRATIVE_TOTAL.name) == [({"result": "model"}, 1.0)]


def test_incident_draft_runs_only_when_incident_trigger_fires() -> None:
    seen_calls: list[str] = []

    def handler(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        text = str(messages)
        if "incident" in text.lower() and '"call": "incident"' in text:
            seen_calls.append("incident")
        elif '"call": "functional_change"' in text:
            seen_calls.append("functional_change")
        else:
            seen_calls.append("lead")
        return _tool_reply(
            [
                {
                    "text": "Factual statement without digits.",
                    "fact_ids": ["listing.merged_prs"],
                    "issue_refs": [],
                }
            ],
            info,
        )

    no_incident = generate_review_narrative(
        _sample_data(with_incident=False),
        model=FunctionModel(handler, model_name="deepseek/deepseek-chat"),
    )
    assert (seen_calls, len(no_incident.paragraphs)) == (["functional_change", "lead"], 2)

    seen_calls.clear()
    with_incident = generate_review_narrative(
        _sample_data(with_incident=True),
        model=FunctionModel(handler, model_name="deepseek/deepseek-chat"),
    )
    assert (seen_calls, len(with_incident.paragraphs)) == (
        ["functional_change", "lead", "incident"],
        3,
    )


def test_large_window_projects_to_headings_and_titles(config: Callable[..., Path]) -> None:
    config(
        ai={
            "tasks": {
                "project_review": {
                    "model": "deepseek/deepseek-chat",
                    "context_window": 200,
                }
            }
        }
    )
    captured_inputs: list[str] = []

    def handler(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        captured_inputs.append(str(messages[-1]))
        return _tool_reply(
            [{"text": "Projected summary.", "fact_ids": ["functional.change"], "issue_refs": []}],
            info,
        )

    long_fact = _fact(
        "openspec.changes",
        [
            {"title": "Tight change title", "body": "HUGE_CHANGE_BODY " * 200},
        ],
        section="changes",
    )
    generate_review_narrative(
        _sample_data(extra_facts=[long_fact]),
        settings=load_settings(),
        model=FunctionModel(handler, model_name="deepseek/deepseek-chat"),
    )

    joined = "\n".join(captured_inputs)
    assert "Tight change title" in joined
    assert "HUGE_CHANGE_BODY" not in joined


def test_cost_cap_refuses_a_call_over_the_cap(
    config: Callable[..., Path], otlp: FakeCollector
) -> None:
    config(
        ai={
            "provider": "gateway",
            "gateway_url": _GATEWAY_URL,
            "price_overrides": {
                "stub-expensive": {
                    "prompt_usd_per_million": 100000.0,
                    "completion_usd_per_million": 100000.0,
                }
            },
            "tasks": {"project_review": {"model": "stub-expensive"}},
        }
    )
    calls = 0

    def never_called(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        nonlocal calls
        calls += 1
        return _tool_reply([{"text": "Should not run.", "fact_ids": [], "issue_refs": []}], info)

    narrative = generate_review_narrative(
        _sample_data(),
        settings=load_settings(),
        model=FunctionModel(never_called, model_name="stub-expensive"),
    )

    assert (calls, narrative.result) == (0, "fallback")
    assert narrative.estimated_cost_usd > DEFAULT_PROJECT_REVIEW_NARRATIVE_MAX_COST_USD
    assert otlp.points(PROJECT_REVIEW_NARRATIVE_TOTAL.name) == [({"result": "fallback"}, 1.0)]


def test_gateway_route_and_spend_stage_project_review(
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    web: WebFake,
    spend_ledger: Any,
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_AI_API_KEY", "sk-gateway")
    config(
        ai={
            "provider": "gateway",
            "gateway_url": _GATEWAY_URL,
            "price_overrides": {
                "stub-model": {"prompt_usd_per_million": 4.0, "completion_usd_per_million": 4.0}
            },
            "tasks": {"project_review": {"model": "stub-model"}},
        }
    )

    def _reply(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content or b"{}")
        assert body["model"] == "stub-model"
        tool_name = body["tools"][0]["function"]["name"]
        payload = {
            "id": "chatcmpl-1",
            "object": "chat.completion",
            "model": "stub-model",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "tool_calls",
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {
                                    "name": tool_name,
                                    "arguments": json.dumps(
                                        {
                                            "response": [
                                                {
                                                    "text": "Gateway test statement without digits.",
                                                    "fact_ids": ["listing.merged_prs"],
                                                    "issue_refs": [4578],
                                                }
                                            ]
                                        }
                                    ),
                                },
                            }
                        ],
                    },
                }
            ],
            "usage": {"prompt_tokens": 500, "completion_tokens": 500, "total_tokens": 1000},
        }
        return httpx2.Response(200, json=payload)

    web.serve(_reply)
    narrative = generate_review_narrative(_sample_data(), settings=load_settings())

    with contextlib.closing(sqlite3.connect(spend_ledger.db_path)) as conn:
        rows = conn.execute(
            "SELECT model, stage, cost_usd FROM ai_spend_records ORDER BY id"
        ).fetchall()

    assert (narrative.result, len(web.sent), rows) == (
        "model",
        2,
        [("stub-model", "project_review", 0.004), ("stub-model", "project_review", 0.004)],
    )


def test_model_timeout_is_shorter_than_job_deadline() -> None:
    assert effective_narrative_timeout(120.0, DEFAULT_PROJECT_REVIEW_JOB_DEADLINE_SECONDS) < (
        DEFAULT_PROJECT_REVIEW_JOB_DEADLINE_SECONDS
    )
    assert effective_narrative_timeout(5000.0, 600.0) < 600.0


def test_golden_replay_v0_111_0_to_v0_112_1() -> None:
    fixture = json.loads(
        (FIXTURES / "project_review" / "narrative_v0.111.0_v0.112.1.json").read_text(
            encoding="utf-8"
        )
    )

    def replay(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        text = str(messages[-1])
        key = "functional_change" if '"call": "functional_change"' in text else "lead"
        return _tool_reply(fixture["replies"][key], info)

    narrative = generate_review_narrative(
        _sample_data(),
        model=FunctionModel(replay, model_name=fixture["model"]),
    )
    assert narrative.result == "model"
    assert [
        {"kind": p.kind, "text": p.text, "source": p.source, "model_name": p.model_name}
        for p in narrative.paragraphs
    ] == fixture["expected_paragraphs"]


def test_run_review_populates_narrative_when_ai_configured(
    tmp_path: Path,
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`run_review` invokes `generate_review_narrative` when AI gateway/key is configured (#10030)."""
    import subprocess

    import yaml

    from devops_cli.exceptions import ConfigurationError
    from devops_cli.roadmap.project_review.catalog import load_catalog
    from devops_cli.roadmap.project_review.data import NarrativeParagraph, ReviewNarrative
    from devops_cli.roadmap.project_review.review import run_review
    from devops_cli.roadmap.project_review.window import parse_window

    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    git_env = {
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    for argv, stamp in (
        (["git", "-C", str(repo_dir), "init", "-b", "main"], "2026-11-01T00:00:00Z"),
        (
            [
                "git",
                "-C",
                str(repo_dir),
                "commit",
                "--allow-empty",
                "-m",
                "chore: base",
            ],
            "2026-11-01T00:00:00Z",
        ),
        (
            ["git", "-C", str(repo_dir), "tag", "-a", "v1.0.0", "-m", "v1.0.0"],
            "2026-11-01T00:00:00Z",
        ),
        (
            [
                "git",
                "-C",
                str(repo_dir),
                "commit",
                "--allow-empty",
                "-m",
                "feat: next",
            ],
            "2026-11-05T00:00:00Z",
        ),
        (
            ["git", "-C", str(repo_dir), "tag", "-a", "v1.1.0", "-m", "v1.1.0"],
            "2026-11-05T00:00:00Z",
        ),
    ):
        subprocess.run(
            argv,
            check=True,
            capture_output=True,
            env={
                **git_env,
                "GIT_AUTHOR_DATE": stamp,
                "GIT_COMMITTER_DATE": stamp,
                "PATH": "/usr/bin:/bin",
            },
        )

    cat_path = tmp_path / "catalog.yaml"
    cat_path.write_text(
        yaml.safe_dump(
            {
                "version": 1,
                "sections": [{"id": "activity", "title": "Activity"}],
                "readers": {},
                "facts": [],
                "disagreements": [],
            }
        ),
        encoding="utf-8",
    )
    now = datetime(2026, 11, 10, 0, 0, tzinfo=UTC)
    window_req = parse_window(version="v1.0.0..v1.1.0", now=now)

    # Unconfigured AI: skips narrative generation cleanly.
    config(data={"dir": str(tmp_path / "data")})
    monkeypatch.delenv("DEVOPS_CLI_AI_API_KEY", raising=False)
    no_ai = run_review(
        repo_dir, "example/project", window_req, catalog=load_catalog(cat_path), now=now
    )
    assert no_ai.narrative is None

    # Configured AI gateway: invokes generate_review_narrative and attaches it.
    config(
        data={"dir": str(tmp_path / "data")},
        ai={"provider": "gateway", "gateway_url": _GATEWAY_URL},
    )
    stub = ReviewNarrative(
        paragraphs=[
            NarrativeParagraph(
                kind="lead", text="Stub narrative.", statements=[], source="fallback"
            )
        ],
        result="fallback",
    )
    monkeypatch.setattr(
        "devops_cli.roadmap.project_review.review.generate_review_narrative",
        lambda _data, **_kwargs: stub,
    )
    with_ai = run_review(
        repo_dir, "example/project", window_req, catalog=load_catalog(cat_path), now=now
    )
    assert with_ai.narrative == stub

    # ConfigurationError during narrative generation degrades cleanly to narrative=None.
    def _raise_cfg(_data: Any, **_kwargs: Any) -> Any:
        raise ConfigurationError("missing model key")

    monkeypatch.setattr(
        "devops_cli.roadmap.project_review.review.generate_review_narrative",
        _raise_cfg,
    )
    degraded = run_review(
        repo_dir, "example/project", window_req, catalog=load_catalog(cat_path), now=now
    )
    assert degraded.narrative is None


@pytest.mark.parametrize(
    "exc_factory",
    [
        lambda: ModelTimeoutError(
            model_name="deepseek/deepseek-chat", message="Request timed out."
        ),
        lambda: ModelHTTPError(
            status_code=503, model_name="deepseek/deepseek-chat", body="upstream busy"
        ),
        lambda: UserError("invalid model settings"),
    ],
    ids=["model-timeout", "model-http-503", "user-error"],
)
def test_model_api_errors_fall_back_to_data_only_narrative(
    otlp: FakeCollector, exc_factory: Any
) -> None:
    """ModelAPIError (including ModelTimeoutError/ModelHTTPError) and UserError fall back cleanly."""

    def failing_handler(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        raise exc_factory()

    narrative = generate_review_narrative(
        _sample_data(),
        model=FunctionModel(failing_handler, model_name="deepseek/deepseek-chat"),
    )

    assert narrative.result == "fallback"
    assert len(narrative.paragraphs) == 2
    assert all(p.source == "fallback" for p in narrative.paragraphs)
    assert all("model-written" not in p.text for p in narrative.paragraphs)
    assert otlp.points(PROJECT_REVIEW_NARRATIVE_TOTAL.name) == [({"result": "fallback"}, 1.0)]


def _fallback_model() -> FunctionModel:
    def failing_handler(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        raise ModelTimeoutError(model_name="deepseek/deepseek-chat", message="Request timed out.")

    return FunctionModel(failing_handler, model_name="deepseek/deepseek-chat")


def test_fallback_narrative_keeps_a_count_of_ten_functional_changes_on_the_page() -> None:
    """A fallback review with 10 functional changes shows `Recorded 10 functional change entries.`"""
    data = _data_with_functional_changes(10)
    narrative = generate_review_narrative(data, model=_fallback_model())

    assert narrative.result == "fallback"
    page = render_review_page(data.model_copy(update={"narrative": narrative}))
    visible_text = _visible_text(page)
    assert "Recorded 10 functional change entries." in visible_text


def test_fallback_narrative_omits_the_functional_change_paragraph_for_a_count_of_zero() -> None:
    """A fallback review with 0 functional changes has no functional change paragraph or section."""
    data = _data_with_functional_changes(0)
    narrative = generate_review_narrative(data, model=_fallback_model())

    assert narrative.result == "fallback"
    assert all(para.kind != "functional_change" for para in narrative.paragraphs)
    page = render_review_page(data.model_copy(update={"narrative": narrative}))
    visible_text = _visible_text(page)
    assert "functional change entries" not in visible_text
    assert 'aria-label="Functional changes"' not in page


def test_fallback_narrative_counts_a_list_value_when_n_is_null() -> None:
    """A fallback review counts the rows of a list value when the fact has no `n`."""
    data = _sample_data()
    others = [fact for fact in data.facts if fact.id != "functional.change"]
    fc = _fact(
        "functional.change",
        [f"feat(scope): functional change {index}" for index in range(3)],
        section="changes",
        unit="changes",
        n=None,
        source="functional",
    )
    data = data.model_copy(update={"facts": [fc, *others]})
    narrative = generate_review_narrative(data, model=_fallback_model())

    assert narrative.result == "fallback"
    page = render_review_page(data.model_copy(update={"narrative": narrative}))
    assert "Recorded 3 functional change entries." in _visible_text(page)


def test_fallback_narrative_omits_the_paragraph_when_the_value_has_no_count() -> None:
    """A fallback review omits the functional change paragraph when the value has no count."""
    data = _sample_data()
    others = [fact for fact in data.facts if fact.id != "functional.change"]
    fc = _fact(
        "functional.change",
        "unexpected",
        section="changes",
        unit="changes",
        n=None,
        source="functional",
    )
    data = data.model_copy(update={"facts": [fc, *others]})
    narrative = generate_review_narrative(data, model=_fallback_model())

    assert narrative.result == "fallback"
    assert all(para.kind != "functional_change" for para in narrative.paragraphs)


def test_a_lasting_rate_limit_ends_the_narrative_inside_its_model_timeout(
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    web: WebFake,
    clock: ClockFake,
) -> None:
    """The wait for the request limit of the gateway stays inside the time limit of the model
    call, so the review falls back to its data before the deadline of the job (#11247)."""
    monkeypatch.setenv("DEVOPS_CLI_AI_API_KEY", "sk-gateway")
    limited = {"error": {"message": "Limit type: requests. Current limit: 120"}}
    sent = serve_llm(
        web, lambda _r: httpx2.Response(429, headers={"retry-after": "60"}, json=limited)
    )
    config(
        ai={
            "provider": "gateway",
            "gateway_url": _GATEWAY_URL,
            "price_overrides": {
                "stub-model": {"prompt_usd_per_million": 1.0, "completion_usd_per_million": 1.0}
            },
            "tasks": {"project_review": {"model": "stub-model"}},
        }
    )
    started = clock.monotonic()

    with Agent.using_sleep(clock.sleep_async):
        narrative = generate_review_narrative(_sample_data())

    assert (narrative.result, len(sent)) == ("fallback", 1)
    assert clock.monotonic() - started < 60
