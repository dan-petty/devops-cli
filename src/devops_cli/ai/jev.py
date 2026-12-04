"""TypeSafe Jev (`typesafe/jev-1.14`) System One decision model integration.

This module implements the TypeSafe Jev cookbook patterns (`https://docs.typesafe.ai/cookbooks`)
on top of `pydantic_ai`'s `Agent` and `SystemOneModel` primitives (#5282):
model routing by calibrated probability and a complexity rubric (`route_with_jev`), the
`auto` mode of agentic tool calls (`build_auto_tool_model`), and shared schema/prompt helpers
used across Jev callers (`prompt_for_state`, `choice_type`, `score_type`).
"""

from __future__ import annotations

import functools
import operator
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Annotated, Any, Final, Literal, cast

from pydantic import Field, JsonValue, create_model
from pydantic_ai import UseEnumMemberDocstrings
from pydantic_ai.messages import StructuredContent, UserContent
from pydantic_ai.models.decision import DecisionModel, DecisionModelSettings, DecisionQuestion

from devops_cli.ai.client.factory import build_agent
from devops_cli.ai.pydantic_ai_bridge import build_auto_tool_model, resolve_pydantic_ai_model
from devops_cli.config.constants import (
    CONST_AI_JEV_CONTEXT_WINDOW,
    CONST_AI_JEV_DEFAULT_BOOLEAN_THRESHOLD,
    CONST_AI_JEV_DEFAULT_ROUTE_THRESHOLD,
    CONST_AI_JEV_HIGH_RISK_THRESHOLD,
    CONST_AI_JEV_MODEL,
)
from devops_cli.config.settings import Settings, load_settings
from devops_cli.exceptions.validation import ValidationError


def context_window(model_name: str = CONST_AI_JEV_MODEL) -> int:
    """The context window that genai-prices gives for `model_name` (#5209).

    The constant is the fallback for a model that the data does not name, so a change of the model
    data changes the window and the diff cap of the completeness check with it.
    """
    from genai_prices.data_snapshot import get_snapshot

    name = model_name.split("/", 1)[-1]
    for provider in get_snapshot().providers:
        for entry in provider.models:
            if entry.id in (name, f"{name}.0") and entry.context_window:
                return entry.context_window
    return CONST_AI_JEV_CONTEXT_WINDOW


def max_diff_tokens() -> int:
    """The diff cap of the Jev completeness check: one fourth of the window (#4308, #5209)."""
    return context_window() // 4


DEFAULT_ROUTING_TIERS: Final[dict[str, str]] = {
    "devops-coder": "Fast local coder tier for routine edits, formatting, and single-file changes.",
    "deepseek-v4.1-flash-1017": (
        "Mid-tier hosted model for multi-file analysis, verification, and standard bug fixes."
    ),
    "claude-sonnet-5-5": (
        "Frontier reasoning tier for complex architecture, security-critical code, and hard repairs."
    ),
}

_COMPLEXITY_RUBRIC: Final[list[JsonValue]] = [
    "0: Trivial lookup, formatting change, or single-line configuration edit.",
    "1: Standard single-module code change or unit test update.",
    "2: Multi-module feature, bug fix, or workflow integration.",
    "3: Complex architectural refactor, security control, or multi-step root-cause repair.",
]


class ComplexityLevel(UseEnumMemberDocstrings, IntEnum):
    """0-3 engineering task complexity rubric for `route_with_jev`."""

    TRIVIAL = 0
    """0: Trivial lookup, formatting change, or single-line configuration edit."""
    STANDARD = 1
    """1: Standard single-module code change or unit test update."""
    MULTI_MODULE = 2
    """2: Multi-module feature, bug fix, or workflow integration."""
    COMPLEX = 3
    """3: Complex architectural refactor, security control, or multi-step root-cause repair."""


@dataclass(frozen=True)
class JevRouteDecision:
    """Calibrated routing decision from `route_with_jev`. `extra_probabilities` holds the Noul
    probability of each question that the caller gave in `extra_questions`, by name, and is empty
    for a call with none (#4284)."""

    selected_model: str
    picked_model: str
    route_probability: float
    route_confidence: float
    probabilities: dict[str, float]
    complexity_score: float
    high_risk_probability: float
    reasoning_effort: Literal["low", "medium", "high"]
    escalated: bool
    extra_probabilities: dict[str, float] = field(default_factory=dict)


def prompt_for_state(state: JsonValue) -> str | list[UserContent]:
    """Build the Agent user prompt so plain strings stay text and dicts travel as `StructuredContent`."""
    if isinstance(state, str):
        return state
    return [StructuredContent(state)]


def choice_type(options: Mapping[str, str | None]) -> Any:
    """Build an annotated pick-one Literal/Union type carrying optional option descriptions."""
    lit_ctor: Any = Literal
    ann_ctor: Any = Annotated
    members: list[Any] = []
    for label, description in options.items():
        lit = lit_ctor[label]
        members.append(ann_ctor[lit, Field(description=description)] if description else lit)
    if len(members) == 1:
        return members[0]
    return functools.reduce(operator.or_, members)


def score_type(levels: Sequence[str]) -> Any:
    """Build a 0..N-1 annotated rubric Union type carrying each level's description."""
    lit_ctor: Any = Literal
    ann_ctor: Any = Annotated
    members = [
        ann_ctor[lit_ctor[index], Field(description=description)]
        for index, description in enumerate(levels)
    ]
    return functools.reduce(operator.or_, members)


def create_jev_model(
    model_name: str = CONST_AI_JEV_MODEL,
    *,
    settings: Settings | None = None,
    route_threshold: float | None = CONST_AI_JEV_DEFAULT_ROUTE_THRESHOLD,
    boolean_threshold: float | None = CONST_AI_JEV_DEFAULT_BOOLEAN_THRESHOLD,
    timeout: float | None = None,
) -> DecisionModel[Any]:
    """Build a configured TypeSafe Jev `DecisionModel` instance."""
    active_settings = settings or load_settings()
    resolved = resolve_pydantic_ai_model(model_name, settings=active_settings)
    model_settings: DecisionModelSettings = {}
    if route_threshold is not None:
        model_settings["decision_route_threshold"] = route_threshold
    if boolean_threshold is not None:
        model_settings["decision_boolean_threshold"] = boolean_threshold
    if timeout is not None:
        model_settings["timeout"] = timeout
    if model_settings and hasattr(resolved, "_settings"):
        merged = dict(getattr(resolved, "_settings", None) or {})
        merged.update(model_settings)
        resolved._settings = merged
    return cast(DecisionModel[Any], resolved)


def _effort_for_score(score: float, *, escalated: bool) -> Literal["low", "medium", "high"]:
    """Map a 0-3 complexity score to a reasoning effort level."""
    if escalated or score >= 2.0:
        return "high"
    if score >= 1.0:
        return "medium"
    return "low"


def route_with_jev(
    state: JsonValue,
    *,
    tiers: Mapping[str, str] | None = None,
    model: DecisionModel[Any] | None = None,
    settings: Settings | None = None,
    route_threshold: float = CONST_AI_JEV_DEFAULT_ROUTE_THRESHOLD,
    high_risk_threshold: float = CONST_AI_JEV_HIGH_RISK_THRESHOLD,
    extra_questions: Mapping[str, DecisionQuestion] | None = None,
) -> JevRouteDecision:
    """Route a task state across model tiers using Jev's probability and rubric primitives."""
    candidate_tiers = dict(tiers or DEFAULT_ROUTING_TIERS)
    if len(candidate_tiers) < 2:
        raise ValidationError("tiers must contain at least two candidate models.")
    decision_model = model or create_jev_model(settings=settings, route_threshold=route_threshold)
    fields: dict[str, Any] = {
        "tier": (
            choice_type(candidate_tiers),
            Field(description="Which model tier best fits this task state?"),
        ),
        "complexity": (
            ComplexityLevel,
            Field(description="How complex is this engineering task?"),
        ),
        "high_risk": (
            float,
            Field(
                ge=0,
                le=1,
                description=(
                    "Does this task modify credentials, access controls, network boundaries, "
                    "cluster secrets, or production state?"
                ),
            ),
        ),
    }
    for name, question in (extra_questions or {}).items():
        desc = (
            question.instructions
            if isinstance(question.instructions, str)
            else str(question.instructions or name)
        )
        fields[name] = (float, Field(ge=0, le=1, description=desc))
    output_model = create_model("JevRouteOutput", **fields)
    agent = build_agent(
        decision_model,
        output_type=output_model,
        settings=settings,
        request_type="decision",
    )
    result = agent.run_sync(prompt_for_state(state))
    details = result.response.provider_details or {}
    tier_probs = dict(details.get("probabilities", {}).get("tier", {}))
    tier_conf = float(details.get("confidence", {}).get("tier", 0.0))
    comp_score = float(
        details.get("scores", {}).get("complexity", float(int(result.output.complexity)))
    )
    picked = str(result.output.tier)
    high_risk_prob = float(result.output.high_risk)
    extra = {name: float(getattr(result.output, name)) for name in (extra_questions or {})}

    picked_prob = float(tier_probs.get(picked, 0.0))
    top_tier = list(candidate_tiers.keys())[-1]
    escalated = (
        high_risk_prob >= high_risk_threshold or picked_prob < route_threshold or comp_score >= 2.5
    )
    selected = top_tier if escalated else picked
    return JevRouteDecision(
        selected_model=selected,
        picked_model=picked,
        route_probability=picked_prob,
        route_confidence=tier_conf,
        probabilities=tier_probs,
        complexity_score=comp_score,
        high_risk_probability=high_risk_prob,
        reasoning_effort=_effort_for_score(comp_score, escalated=escalated),
        escalated=escalated,
        extra_probabilities=extra,
    )


__all__ = [
    "DEFAULT_ROUTING_TIERS",
    "ComplexityLevel",
    "JevRouteDecision",
    "build_auto_tool_model",
    "choice_type",
    "context_window",
    "create_jev_model",
    "max_diff_tokens",
    "prompt_for_state",
    "route_with_jev",
    "score_type",
]
