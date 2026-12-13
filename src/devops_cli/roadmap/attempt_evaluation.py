"""Optional post-attempt evaluation step and run-fact digest (#5525)."""

from __future__ import annotations

import hashlib
import logging
import re
from collections import Counter
from typing import TYPE_CHECKING, Any, Final

from pydantic import BaseModel, Field, create_model

from devops_cli.ai.client.factory import build_agent
from devops_cli.ai.client.structured import StructuredReply, structured_output_type
from devops_cli.ai.jev import choice_type, create_jev_model, prompt_for_state
from devops_cli.config.defaults import DEFAULT_ROADMAP_EVALUATE_SAMPLE, EvaluateMode
from devops_cli.config.settings import load_settings
from devops_cli.roadmap.agent_run import RunTrace, ToolOutcome

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from devops_cli.roadmap.job_result import AttemptContext, RoadmapJob

logger = logging.getLogger(__name__)

EVALUATION_LINE_PREFIX: Final = "roadmap job evaluation:"
_SAFE_NAME_RE: Final = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_FINDING_LINE_RE: Final = re.compile(r"^\s*-\s+\*\*[A-Za-z0-9_-]+\*\*")
_READ_TOOLS: Final = frozenset({"ai_read", "read_file", "view_file"})
_SEARCH_TOOLS: Final = frozenset(
    {"find_by_name", "grep", "grep_search", "list_files", "rg", "search_files"}
)


class PhaseFact(BaseModel):
    """Timing and output-size summary for one attempt phase."""

    name: str
    seconds: float = 0.0
    size: int = 0


class RunFacts(BaseModel):
    """Deterministic digest extracted from an attempt's tool traces and phases."""

    tool_calls: dict[str, int] = Field(default_factory=dict)
    repeat_reads: int | None = None
    repeat_searches: int | None = None
    tool_errors: int | None = None
    context_tokens: int | None = None
    open_findings: int | None = None
    phases: list[PhaseFact] = Field(default_factory=list)


class EvaluationQuestion(BaseModel):
    """Closed choice question asked of the decision model."""

    name: str
    prompt: str
    options: dict[str, str]


class EvaluationAnswer(BaseModel):
    """Normalized closed answer with probabilities summing to 1."""

    question: str
    selected: str
    probability: float
    options: dict[str, float]


def sanitize_name(value: str) -> str:
    """Restrict logged evaluation identifiers to safe bounded tokens."""
    return value if _SAFE_NAME_RE.match(value) else "other"


def count_open_findings(plan_state_text: str | None) -> int:
    """Count unresolved review findings recorded in a plan-state comment."""
    if not plan_state_text:
        return 0
    return sum(1 for line in plan_state_text.splitlines() if _FINDING_LINE_RE.match(line))


def _collect_trace_stats(traces: Sequence[RunTrace]) -> tuple[dict[str, int], int, int, int]:
    """Summarize tool calls, repeated reads/searches, and errors across attempt traces."""
    tool_counts: Counter[str] = Counter()
    seen_reads: set[tuple[str, str]] = set()
    seen_searches: set[tuple[str, str]] = set()
    repeat_reads = 0
    repeat_searches = 0
    tool_errors = 0

    for trace in traces:
        for call in trace.tool_calls:
            tool_counts[call.name] += 1
            if call.outcome is ToolOutcome.ERROR:
                tool_errors += 1
            key = (call.name, call.argument.strip())
            if call.name in _READ_TOOLS:
                if key in seen_reads:
                    repeat_reads += 1
                else:
                    seen_reads.add(key)
            elif call.name in _SEARCH_TOOLS:
                if key in seen_searches:
                    repeat_searches += 1
                else:
                    seen_searches.add(key)
    return dict(sorted(tool_counts.items())), repeat_reads, repeat_searches, tool_errors


def build_run_facts(
    *,
    traces: Sequence[RunTrace] = (),
    phases: Sequence[PhaseFact] = (),
    plan_state_text: str | None = None,
    context_tokens: int | None = None,
    attempt_context: AttemptContext | None = None,
    open_findings: int | None = None,
) -> RunFacts:
    """Build deterministic run facts from agent traces, phases, and plan state."""
    has_traces = bool(traces)
    tool_calls, trace_repeats, trace_searches, trace_errors = _collect_trace_stats(traces)
    repeat_reads: int | None = trace_repeats if has_traces else None
    repeat_searches: int | None = trace_searches if has_traces else None
    tool_errors: int | None = trace_errors if has_traces else None

    resolved_tokens = context_tokens
    if resolved_tokens is None:
        resolved_tokens = next(
            (
                trace.first_request_input_tokens
                for trace in traces
                if trace.first_request_input_tokens > 0
            ),
            None,
        )
    if (
        resolved_tokens is None
        and attempt_context is not None
        and attempt_context.input_token_samples
    ):
        resolved_tokens = attempt_context.input_token_samples[0]
    if (
        (tool_errors is None or tool_errors == 0)
        and attempt_context is not None
        and attempt_context.tool_errors
    ):
        tool_errors = attempt_context.tool_errors

    resolved_findings: int | None = (
        open_findings
        if open_findings is not None
        else (count_open_findings(plan_state_text) if plan_state_text is not None else None)
    )
    return RunFacts(
        tool_calls=tool_calls,
        repeat_reads=repeat_reads,
        repeat_searches=repeat_searches,
        tool_errors=tool_errors,
        context_tokens=resolved_tokens,
        open_findings=resolved_findings,
        phases=list(phases),
    )


def normalize_answer(question: str, option_probs: Mapping[str, float]) -> EvaluationAnswer:
    """Normalize option probabilities to sum to 1 and pick the highest-probability answer."""
    cleaned = {key: max(0.0, float(prob)) for key, prob in option_probs.items()}
    if not cleaned:
        return EvaluationAnswer(
            question=question,
            selected="other",
            probability=1.0,
            options={"other": 1.0},
        )
    total = sum(cleaned.values())
    if total <= 0.0:
        uniform = 1.0 / len(cleaned)
        normalized = {key: uniform for key in cleaned}
    else:
        normalized = {key: prob / total for key, prob in cleaned.items()}
    selected = max(normalized, key=lambda key: normalized[key])
    return EvaluationAnswer(
        question=question,
        selected=selected,
        probability=normalized[selected],
        options=normalized,
    )


def should_evaluate(
    mode: EvaluateMode | str,
    *,
    sample_share: float,
    job: RoadmapJob | str,
    repo: str,
    item: int,
    attempt: int,
    success: bool,
) -> bool:
    """Decide whether to evaluate an attempt under the configured mode and rate."""
    parsed = EvaluateMode(str(mode))
    if parsed is EvaluateMode.OFF:
        return False
    if parsed is EvaluateMode.ALL:
        return True
    if parsed is EvaluateMode.FAILURES:
        return not success
    clamped = max(0.0, min(1.0, float(sample_share)))
    job_name = job.value if hasattr(job, "value") else str(job)
    digest = hashlib.sha256(f"{job_name}:{repo}:{item}:{attempt}".encode()).digest()
    fraction = int.from_bytes(digest[:8], "big") / float(1 << 64)
    return fraction < clamped


def questions_for_job(job: RoadmapJob | str) -> tuple[EvaluationQuestion, ...]:
    """Return closed rubric questions for an evaluated roadmap job attempt."""
    _ = job
    return (
        EvaluationQuestion(
            name="cause",
            prompt="Which primary cause explains this attempt outcome?",
            options={
                "none": "Completed without a defect",
                "unclear_issue": "Ambiguous or underspecified issue text",
                "missing_context": "Missing codebase context or file discovery",
                "tool_error": "Tool failure, timeout, or transient error",
                "plan_defect": "Flawed plan, verification gap, or wrong edit",
                "external_gate": "CI flake, external service, or review gate",
            },
        ),
        EvaluationQuestion(
            name="repeated_common_info",
            prompt="Did the attempt repeatedly read or search common targets?",
            options={
                "no": "Normal read and search pattern",
                "yes": "Repeated reads or searches of the same target",
            },
        ),
        EvaluationQuestion(
            name="open_findings_scope",
            prompt="What is the scope of unresolved review findings on this item?",
            options={
                "none": "No unresolved open findings",
                "plan_defect": "Findings inside the planned scope",
                "outside_issue": "Findings outside this issue scope",
            },
        ),
    )


def ask_decision_model(
    job: RoadmapJob | str,
    facts: RunFacts,
    questions: Sequence[EvaluationQuestion],
) -> dict[str, dict[str, float]]:
    """Ask the configured decision model to score closed evaluation questions."""
    settings = load_settings()
    decision_model = create_jev_model(settings=settings)
    fields: dict[str, Any] = {
        question.name: (choice_type(question.options), Field(description=question.prompt))
        for question in questions
    }
    output_model = create_model("AttemptEvaluationOutput", __base__=StructuredReply, **fields)
    agent = build_agent(
        decision_model,
        output_type=structured_output_type(output_model),
        settings=settings,
        request_type="decision",
        name="attempt_evaluation",
    )
    job_name = job.value if hasattr(job, "value") else str(job)
    state = {
        "job": job_name,
        "facts": facts.model_dump(mode="json"),
    }
    result = agent.run_sync(prompt_for_state(state))
    details = result.response.provider_details or {}
    probs_map = details.get("probabilities", {})
    out: dict[str, dict[str, float]] = {}
    for question in questions:
        q_probs = probs_map.get(question.name)
        if isinstance(q_probs, dict) and q_probs:
            out[question.name] = {str(k): float(v) for k, v in q_probs.items()}
        else:
            picked = str(getattr(result.output, question.name, "other"))
            out[question.name] = {picked: 1.0}
    return out


def _format_count(value: int | None) -> str:
    return "unknown" if value is None else str(value)


def format_evaluation_line(
    *,
    job: RoadmapJob | str,
    repo: str,
    item: int,
    attempt: int,
    outcome: str,
    facts: RunFacts,
    answers: Sequence[EvaluationAnswer],
) -> str:
    """Format a bounded single-line `roadmap job evaluation:` record."""
    job_name = job.value if hasattr(job, "value") else str(job)
    parts = [
        EVALUATION_LINE_PREFIX,
        f"job={sanitize_name(job_name)}",
        f"repo={repo}",
        f"item=#{item}",
        f"attempt={attempt}",
        f"outcome={sanitize_name(outcome)}",
        f"repeat_reads={_format_count(facts.repeat_reads)}",
        f"repeat_searches={_format_count(facts.repeat_searches)}",
        f"tool_errors={_format_count(facts.tool_errors)}",
        f"context_tokens={_format_count(facts.context_tokens)}",
        f"open_findings={_format_count(facts.open_findings)}",
    ]
    for answer in answers:
        q_name = sanitize_name(answer.question)
        sel = sanitize_name(answer.selected)
        parts.append(f"{q_name}={sel}")
        parts.append(f"{q_name}_prob={answer.probability:.2f}")
    return " ".join(parts)


def evaluate_attempt(
    *,
    job: RoadmapJob,
    repo: str,
    item: int,
    attempt: int,
    success: bool,
    mode: EvaluateMode | str,
    sample_share: float = DEFAULT_ROADMAP_EVALUATE_SAMPLE,
    facts: RunFacts | None = None,
    ask_model: Callable[
        [RoadmapJob, RunFacts, Sequence[EvaluationQuestion]], Mapping[str, Mapping[str, float]]
    ]
    | None = None,
) -> str | None:
    """Optionally run post-attempt evaluation and emit one structured log line."""
    if not should_evaluate(
        mode,
        sample_share=sample_share,
        job=job,
        repo=repo,
        item=item,
        attempt=attempt,
        success=success,
    ):
        return None

    resolved_facts = facts or RunFacts()
    questions = questions_for_job(job)
    caller = ask_model or ask_decision_model
    try:
        raw_probs = caller(job, resolved_facts, questions)
        answers = [normalize_answer(question, probs) for question, probs in raw_probs.items()]
        line = format_evaluation_line(
            job=job,
            repo=repo,
            item=item,
            attempt=attempt,
            outcome="ok",
            facts=resolved_facts,
            answers=answers,
        )
    except Exception as exc:  # noqa: BLE001 — observer-only step must never fail the job
        logger.debug("attempt evaluation unavailable for %s #%d: %s", job.value, item, exc)
        line = format_evaluation_line(
            job=job,
            repo=repo,
            item=item,
            attempt=attempt,
            outcome="unavailable",
            facts=resolved_facts,
            answers=(),
        )
    logger.info("%s", line)
    return line


__all__ = [
    "EVALUATION_LINE_PREFIX",
    "EvaluateMode",
    "EvaluationAnswer",
    "EvaluationQuestion",
    "PhaseFact",
    "RunFacts",
    "ask_decision_model",
    "build_run_facts",
    "count_open_findings",
    "evaluate_attempt",
    "format_evaluation_line",
    "normalize_answer",
    "questions_for_job",
    "sanitize_name",
    "should_evaluate",
]
