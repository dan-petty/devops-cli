"""Model-written and validated narrative generation for project review reports (#4726)."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Final

from pydantic_ai import ModelRetry, UnexpectedModelBehavior
from pydantic_ai.exceptions import ModelAPIError, UserError

from devops_cli.ai.client.factory import build_agent
from devops_cli.ai.client.models import AIClientError
from devops_cli.ai.client.structured import structured_output_type
from devops_cli.ai.spend.pricing import PricingRegistry
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.defaults import (
    DEFAULT_PROJECT_REVIEW_ESTIMATED_COMPLETION_TOKENS,
    DEFAULT_PROJECT_REVIEW_MODEL_TIMEOUT_SECONDS,
    DEFAULT_PROJECT_REVIEW_NARRATIVE_MAX_COST_USD,
)
from devops_cli.config.settings import AIConfig, Settings, load_settings
from devops_cli.roadmap.project_review.data import (
    Fact,
    FactStatus,
    NarrativeKind,
    NarrativeParagraph,
    NarrativeSource,
    ReviewData,
    ReviewNarrative,
    Statement,
)
from devops_cli.telemetry.instruments import PROJECT_REVIEW_NARRATIVE_TOTAL, emit

_PROMPT_FILE: Final = "project_review_narrative.md"
_DIGIT_RE: Final = re.compile(r"\d")
_ISSUE_REF_RE: Final = re.compile(r"#(\d+)")
_CHARS_PER_TOKEN: Final = 4
_PROJECT_REVIEW_STAGE: Final = "project_review"
_MIN_TIMEOUT_HEADROOM_SECONDS: Final = 5.0


def effective_narrative_timeout(task_timeout: float, job_deadline_seconds: float) -> float:
    """Return a positive model call timeout strictly shorter than `job_deadline_seconds`."""
    ceiling = max(0.1, job_deadline_seconds - _MIN_TIMEOUT_HEADROOM_SECONDS)
    if ceiling >= job_deadline_seconds:
        ceiling = job_deadline_seconds * 0.5
    return min(float(task_timeout), ceiling)


def _scan_issue_refs(value: Any, found: set[int]) -> None:
    """Recursively collect `#<n>` issue references and issue fields from structured data."""
    if isinstance(value, str):
        for match in _ISSUE_REF_RE.findall(value):
            found.add(int(match))
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if key in {"issue", "issue_number", "number"} and isinstance(item, int):
                found.add(item)
            else:
                _scan_issue_refs(item, found)
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            _scan_issue_refs(item, found)


def _known_issue_numbers(data: ReviewData) -> frozenset[int]:
    """Return every issue number referenced inside `data.facts` and `data.sre`."""
    found: set[int] = set()
    for fact in data.facts:
        _scan_issue_refs(fact.value, found)
    if data.sre and data.sre.incident:
        _scan_issue_refs(data.sre.incident.summary, found)
        for item in data.sre.incident.action_items:
            _scan_issue_refs(item.issue, found)
    if data.self_improvement is not None:
        for collection in (
            data.self_improvement.effects,
            data.self_improvement.owner_decisions,
            data.self_improvement.invalid_signal_lines,
            data.self_improvement.signal_links,
        ):
            _scan_issue_refs(collection, found)
    return frozenset(found)


def _compact_fact_value(value: Any) -> Any:
    """Keep only headings and change titles from large nested fact values."""
    if isinstance(value, Mapping):
        for key in ("title", "name", "heading", "summary"):
            if key in value and isinstance(value[key], str):
                return {key: value[key]}
        return {k: _compact_fact_value(v) for k, v in value.items() if k != "body"}
    if isinstance(value, list):
        return [_compact_fact_value(item) for item in value]
    return value


def _serialize_facts(facts: Sequence[Fact], *, compact: bool) -> list[dict[str, Any]]:
    """Serialize facts either in full or projected to headings and change titles."""
    rows: list[dict[str, Any]] = []
    for fact in facts:
        if fact.status is not FactStatus.OK:
            continue
        val = _compact_fact_value(fact.value) if compact else fact.value
        rows.append(
            {"id": fact.id, "section": fact.section, "value": val, "unit": fact.unit, "n": fact.n}
        )
    return rows


def _call_facts(data: ReviewData, call_kind: NarrativeKind) -> list[Fact]:
    """Select relevant facts for a narrative call kind."""
    if call_kind == "functional_change":
        selected = [
            f
            for f in data.facts
            if f.section == "changes" or f.id.startswith("openspec.") or f.id == "functional.change"
        ]
        return selected or list(data.facts)
    return list(data.facts)


def _build_call_payload(
    data: ReviewData,
    call_kind: NarrativeKind,
    *,
    system_prompt: str,
    context_window: int,
    known_issues: Iterable[int],
) -> str:
    """Build JSON input for `call_kind`, projecting large inputs down when over `context_window`."""
    selected = _call_facts(data, call_kind)
    issue_list = sorted(known_issues)
    base: dict[str, Any] = {
        "call": call_kind,
        "repo": data.repo,
        "window": data.window.id,
        "issues": issue_list,
    }
    if call_kind == "incident" and data.sre and data.sre.incident:
        base["incident"] = {
            "summary": data.sre.incident.summary,
            "triggers": data.sre.incident.triggers,
            "root_cause": data.sre.incident.root_cause,
        }
    full_payload = json.dumps({**base, "facts": _serialize_facts(selected, compact=False)})
    est_tokens = (len(system_prompt) + len(full_payload)) // _CHARS_PER_TOKEN
    if est_tokens <= context_window:
        return full_payload
    return json.dumps({**base, "facts": _serialize_facts(selected, compact=True)})


def _numeric_from_fact(fact: Fact) -> str:
    """Extract the verified numeric display value from a cited `Fact`."""
    if isinstance(fact.value, (int, float)) and not isinstance(fact.value, bool):
        return str(fact.value)
    if fact.n is not None:
        return str(fact.n)
    if isinstance(fact.value, list):
        return str(len(fact.value))
    return str(fact.value)


def statement_parts(stmt: Statement, facts_by_id: Mapping[str, Fact]) -> tuple[str, str]:
    """Return the statement text and its tag of verified numbers and issue refs (`[id: n]`)."""
    parts = [f"{fid}: {_numeric_from_fact(facts_by_id[fid])}" for fid in stmt.fact_ids]
    if stmt.issue_refs:
        refs = ", ".join(f"#{ref}" for ref in stmt.issue_refs)
        parts.append(f"issues: {refs}")
    return stmt.text.strip(), (f"[{'; '.join(parts)}]" if parts else "")


def _render_statement(stmt: Statement, facts_by_id: Mapping[str, Fact]) -> str:
    """Render one validated statement alongside verified numbers and issue refs."""
    text, tag = statement_parts(stmt, facts_by_id)
    return f"{text} {tag}" if tag else text


def _functional_change_count(ok_facts: Sequence[Fact]) -> int:
    """Return the functional change count of the window, or 0 when no `ok` fact holds one."""
    fact = next((f for f in ok_facts if f.id == "functional.change"), None)
    if fact is None:
        return 0
    if fact.n is not None:
        return fact.n
    if isinstance(fact.value, list):
        return len(fact.value)
    return 0


def _fallback_paragraphs(
    data: ReviewData, calls: Sequence[NarrativeKind]
) -> list[NarrativeParagraph]:
    """Build deterministic data-only fallback prose when model prose is unavailable or refused."""
    ok_facts = [fact for fact in data.facts if fact.status is FactStatus.OK]
    lead_facts = ", ".join(f"{f.id}={_numeric_from_fact(f)}" for f in ok_facts[:3])
    paragraphs: list[NarrativeParagraph] = []
    for call_kind in calls:
        if call_kind == "functional_change":
            count = _functional_change_count(ok_facts)
            if count == 0:
                continue
            text = f"Recorded {count} functional change entries."
        elif call_kind == "incident" and data.sre and data.sre.incident:
            text = data.sre.incident.summary
        else:
            text = f"Measured {len(ok_facts)} catalog metrics ({lead_facts or 'none'})."
        paragraphs.append(
            NarrativeParagraph(kind=call_kind, text=text, statements=[], source="fallback")
        )
    return paragraphs


def _estimate_run_cost(
    payloads: Sequence[str],
    *,
    system_prompt: str,
    settings: Settings,
    task_cfg: AIConfig,
    model_name: str,
) -> float:
    """Estimate USD cost across all planned narrative requests using `PricingRegistry`."""
    registry = PricingRegistry(settings=settings)
    server = task_cfg.gateway_url or task_cfg.api_base_url
    total = 0.0
    for payload in payloads:
        prompt_tokens = max(1, (len(system_prompt) + len(payload)) // _CHARS_PER_TOKEN)
        cost = registry.calculate_request_cost(
            model=model_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=DEFAULT_PROJECT_REVIEW_ESTIMATED_COMPLETION_TOKENS,
            server=server,
            provider=task_cfg.provider,
        )
        total += cost.cost_usd
    return round(total, 6)


def _validate_statements(
    output: list[Statement],
    *,
    facts_by_id: Mapping[str, Fact],
    known_issues: frozenset[int],
) -> list[Statement]:
    """Validate statements have zero digits and cite only known facts and issues."""
    if not output:
        raise ModelRetry("Return at least one narrative statement.")
    for stmt in output:
        if _DIGIT_RE.search(stmt.text):
            raise ModelRetry("Statement text must contain zero digits; cite fact_ids instead.")
        for fid in stmt.fact_ids:
            if fid not in facts_by_id:
                raise ModelRetry(f"Unknown fact_id '{fid}'. Cite only ids in facts.")
        for ref in stmt.issue_refs:
            if ref not in known_issues:
                raise ModelRetry(f"Unknown issue_ref #{ref}. Cite only issues in data.")
    return output


def _resolved_model_name(model: Any, task_cfg: AIConfig) -> str:
    """Resolve the model name label recorded in narrative metadata and cost estimates."""
    if model is not None:
        raw = getattr(model, "model_name", None) or getattr(model, "model_id", None)
        if raw:
            return str(raw)
    return task_cfg.model


def _build_validated_agent(
    *,
    model: Any,
    settings: Settings,
    system_prompt: str,
    facts_by_id: Mapping[str, Fact],
    known_issues: frozenset[int],
) -> Any:
    """Build `pydantic-ai` narrative agent with 1 retry and strict output validators."""
    agent = build_agent(
        model=model,
        task="project_review",
        output_type=structured_output_type(list[Statement]),
        instructions=system_prompt,
        retries=1,
        settings=settings,
        stage=_PROJECT_REVIEW_STAGE,
        name="project_review_narrative",
    )

    def _check_output(output: list[Statement]) -> list[Statement]:
        return _validate_statements(output, facts_by_id=facts_by_id, known_issues=known_issues)

    agent.output_validator(_check_output)
    return agent


def _emit_fallback(
    data: ReviewData,
    calls: Sequence[NarrativeKind],
    *,
    model_name: str,
    estimated_cost: float,
) -> ReviewNarrative:
    emit(PROJECT_REVIEW_NARRATIVE_TOTAL, 1, {"result": "fallback"})
    return ReviewNarrative(
        paragraphs=_fallback_paragraphs(data, calls),
        result="fallback",
        model_name=model_name,
        estimated_cost_usd=estimated_cost,
    )


def generate_review_narrative(
    data: ReviewData,
    *,
    settings: Settings | None = None,
    model: Any = None,
    max_cost_usd: float | None = None,
    job_deadline_seconds: float | None = None,
) -> ReviewNarrative:
    """Generate validated model-written or data-only fallback narrative paragraphs (#4726)."""
    active = settings or load_settings()
    task_cfg = active.ai.for_task("project_review")
    review_cfg = active.roadmap.project_review
    cap_usd = (
        max_cost_usd
        if max_cost_usd is not None
        else getattr(
            review_cfg, "narrative_max_cost_usd", DEFAULT_PROJECT_REVIEW_NARRATIVE_MAX_COST_USD
        )
    )
    deadline = (
        job_deadline_seconds
        if job_deadline_seconds is not None
        else review_cfg.job_deadline_seconds
    )
    timeout_s = effective_narrative_timeout(
        float(
            task_cfg.timeout
            if task_cfg.timeout is not None
            else DEFAULT_PROJECT_REVIEW_MODEL_TIMEOUT_SECONDS
        ),
        float(deadline),
    )

    system_prompt = load_task_prompt(_PROMPT_FILE)
    facts_by_id = {fact.id: fact for fact in data.facts}
    known_issues = _known_issue_numbers(data)
    has_incident = bool(data.sre and data.sre.incident is not None)
    calls: tuple[NarrativeKind, ...] = (
        ("functional_change", "lead", "incident") if has_incident else ("functional_change", "lead")
    )
    payloads = [
        _build_call_payload(
            data,
            kind,
            system_prompt=system_prompt,
            context_window=task_cfg.context_window,
            known_issues=known_issues,
        )
        for kind in calls
    ]
    model_name = _resolved_model_name(model, task_cfg)
    estimated_cost = _estimate_run_cost(
        payloads,
        system_prompt=system_prompt,
        settings=active,
        task_cfg=task_cfg,
        model_name=model_name,
    )
    if estimated_cost > cap_usd:
        return _emit_fallback(data, calls, model_name=model_name, estimated_cost=estimated_cost)

    agent = _build_validated_agent(
        model=model,
        settings=active,
        system_prompt=system_prompt,
        facts_by_id=facts_by_id,
        known_issues=known_issues,
    )
    paragraphs: list[NarrativeParagraph] = []
    try:
        for kind, payload in zip(calls, payloads, strict=True):
            # `request_timeout` is the deadline of the call, so a wait for the request limit of the
            # gateway ends inside it too (#11247).
            result = agent.run_sync(
                payload, model_settings={"timeout": timeout_s, "request_timeout": timeout_s}
            )
            statements: list[Statement] = list(result.output)
            rendered = " ".join(_render_statement(stmt, facts_by_id) for stmt in statements)
            paragraphs.append(
                NarrativeParagraph(
                    kind=kind,
                    text=rendered,
                    statements=statements,
                    source="model",
                    model_name=model_name,
                )
            )
    except (
        ModelAPIError,
        UnexpectedModelBehavior,
        ModelRetry,
        UserError,
        AIClientError,
        TimeoutError,
        OSError,
    ):
        return _emit_fallback(data, calls, model_name=model_name, estimated_cost=estimated_cost)

    emit(PROJECT_REVIEW_NARRATIVE_TOTAL, 1, {"result": "model"})
    return ReviewNarrative(
        paragraphs=paragraphs,
        result="model",
        model_name=model_name,
        estimated_cost_usd=estimated_cost,
    )


__all__ = [
    "NarrativeKind",
    "NarrativeParagraph",
    "NarrativeSource",
    "ReviewNarrative",
    "Statement",
    "effective_narrative_timeout",
    "generate_review_narrative",
    "statement_parts",
]
