"""Deterministic fixed-corpus persona lens chat evaluation via `pydantic_evals` (#5818)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic import ValidationError as PydanticValidationError

from devops_cli.ai.personas import (
    PERSONAS,
    chat_prompt_digest,
    generic_chat_prompt,
    load_persona_definition,
)
from devops_cli.ai.personas.lens import (
    FindingSignal,
    LensChoice,
    LensEvidence,
    load_lens_rules,
    select_lens,
)
from devops_cli.exceptions.validation import ValidationError

_DEFAULT_CORPUS_PATH = Path(__file__).with_name("chat_eval_corpus.json")


class ChatEvalFinding(BaseModel):
    """Serializable finding signal attached to one corpus item."""

    model_config = ConfigDict(frozen=True)

    producer: str
    cwe: str | None = None


class ChatEvalItem(BaseModel):
    """One fixed-corpus evaluation prompt and its expected ground-truth facts."""

    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1)
    prompt: str = Field(min_length=1)
    expected_facts: tuple[str, ...] = Field(min_length=1)
    paths: tuple[str, ...] = ()
    labels: tuple[str, ...] = ()
    findings: tuple[ChatEvalFinding, ...] = ()
    step_role: str | None = None

    def to_evidence(self) -> LensEvidence:
        """Convert item signals into `LensEvidence` for `select_lens`."""
        return LensEvidence(
            step_role=self.step_role,
            findings=tuple(
                FindingSignal(producer=finding.producer, cwe=finding.cwe)
                for finding in self.findings
            ),
            paths=self.paths,
            labels=self.labels,
        )


class ChatEvalCorpus(BaseModel):
    """Packaged or fixture chat evaluation manifest holding threshold and corpus items."""

    model_config = ConfigDict(frozen=True)

    threshold: float = Field(ge=0.0, le=1.0)
    items: tuple[ChatEvalItem, ...] = Field(min_length=1)


@dataclass(frozen=True)
class ChatEvalThresholdVerdict:
    """Comparison outcome between lens pass rate and generic pass rate against `threshold`."""

    lens_pass_rate: float
    generic_pass_rate: float
    difference: float
    threshold: float
    improves: bool
    summary: str


class ChatEvalRow(BaseModel):
    """One recorded model call outcome for an item and prompt arm."""

    model_config = ConfigDict(frozen=True)

    item_id: str
    arm: Literal["generic", "lens"]
    lens: str
    rule_id: str
    chat_prompt_digest: str
    passed: bool
    matched_facts: tuple[str, ...] = ()
    missing_facts: tuple[str, ...] = ()


class ChatEvalReport(BaseModel):
    """Aggregate report of a fixed-corpus dual-arm chat evaluation."""

    model_config = ConfigDict(frozen=True)

    corpus_digest: str
    threshold: float
    items: int
    generic_pass_rate: float
    lens_pass_rate: float
    difference: float
    improves: bool
    summary: str
    rows: tuple[ChatEvalRow, ...]


def default_corpus_path() -> Path:
    """Return the path of the packaged chat evaluation JSON manifest."""
    return _DEFAULT_CORPUS_PATH


def _validate_raw_item(raw: Any, index: int) -> ChatEvalItem:
    if not isinstance(raw, dict):
        raise ValidationError(f"Corpus item at index {index} must be a JSON object.")
    item_label = str(raw.get("id") or f"index {index}")
    for field in ("id", "prompt", "expected_facts"):
        if field not in raw or raw[field] in (None, "", []):
            raise ValidationError(
                f"Corpus item {item_label!r} is missing required field {field!r}."
            )
    try:
        item = ChatEvalItem.model_validate(raw)
    except PydanticValidationError as exc:
        raise ValidationError(f"Corpus item {item_label!r} is invalid: {exc}") from exc
    if any(not fact.strip() for fact in item.expected_facts):
        raise ValidationError(f"Corpus item {item_label!r} has an empty entry in 'expected_facts'.")
    return item


def load_chat_eval_corpus(path: Path | None = None) -> ChatEvalCorpus:
    """Load and strictly validate a chat evaluation corpus JSON manifest."""
    target = _DEFAULT_CORPUS_PATH if path is None else path
    try:
        raw_doc = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationError(f"Could not read corpus manifest {target}: {exc}") from exc

    if not isinstance(raw_doc, dict):
        raise ValidationError(f"Corpus manifest {target} must be a JSON object.")
    if "threshold" not in raw_doc:
        raise ValidationError(f"Corpus manifest {target} is missing required field 'threshold'.")
    raw_items = raw_doc.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise ValidationError(f"Corpus manifest {target} must define a non-empty 'items' list.")

    seen_ids: set[str] = set()
    validated_items: list[ChatEvalItem] = []
    for index, raw_item in enumerate(raw_items):
        item = _validate_raw_item(raw_item, index)
        if item.id in seen_ids:
            raise ValidationError(f"Duplicate corpus item id {item.id!r} in {target}.")
        seen_ids.add(item.id)
        validated_items.append(item)

    try:
        return ChatEvalCorpus(
            threshold=raw_doc["threshold"],
            items=tuple(validated_items),
        )
    except PydanticValidationError as exc:
        raise ValidationError(f"Invalid corpus manifest {target}: {exc}") from exc


def compute_arm_prompt_and_digest(
    choice: LensChoice | None,
    *,
    personas_dir: Path | None = None,
    tasks_dir: Path | None = None,
) -> tuple[str, str]:
    """Build the system prompt and `chat_prompt_digest` for generic (`None`) or lens arm."""
    if choice is None or choice.lens is None:
        prompt_text = generic_chat_prompt(tasks_dir=tasks_dir)
    elif personas_dir is None and tasks_dir is None:
        prompt_text = PERSONAS[choice.lens].chat_prompt
    else:
        prompt_text = load_persona_definition(
            choice.lens,
            personas_dir=personas_dir,
            tasks_dir=tasks_dir,
        ).chat_prompt
    return prompt_text, chat_prompt_digest(prompt_text)


def score_threshold_verdict(
    *,
    lens_pass_rate: float,
    generic_pass_rate: float,
    threshold: float,
) -> ChatEvalThresholdVerdict:
    """Determine whether selected lens beats generic strictly above `threshold`."""
    diff = lens_pass_rate - generic_pass_rate
    improves = diff > threshold
    if improves:
        summary = (
            f"Selected persona lens improves pass rate by {diff:.3f}, "
            f"above threshold {threshold:.2f}."
        )
    else:
        summary = (
            f"Selected persona lens does not improve pass rate by more than "
            f"threshold {threshold:.2f} (diff={diff:.3f})."
        )
    return ChatEvalThresholdVerdict(
        lens_pass_rate=lens_pass_rate,
        generic_pass_rate=generic_pass_rate,
        difference=diff,
        threshold=threshold,
        improves=improves,
        summary=summary,
    )


def _match_facts(reply_text: str, expected_facts: tuple[str, ...]) -> tuple[list[str], list[str]]:
    lowered = reply_text.casefold()
    matched = [fact for fact in expected_facts if fact.casefold() in lowered]
    missing = [fact for fact in expected_facts if fact.casefold() not in lowered]
    return matched, missing


def evaluate_chat_corpus(
    manifest: ChatEvalCorpus,
    *,
    client: Any,
    personas_dir: Path | None = None,
    tasks_dir: Path | None = None,
) -> ChatEvalReport:
    """Run generic and selected-lens arms on `manifest` using `pydantic_evals` deterministically."""
    from dataclasses import dataclass as dc_dataclass

    from pydantic_evals import Case, Dataset
    from pydantic_evals.evaluators import EvaluationReason, Evaluator, EvaluatorContext

    from devops_cli.ai.run_store import digest as content_digest

    @dc_dataclass
    class _ArmInput:
        item: ChatEvalItem
        arm: Literal["generic", "lens"]
        lens: str
        rule_id: str
        system_prompt: str
        prompt_digest: str

    @dc_dataclass
    class _FactMatchEvaluator(Evaluator[_ArmInput, str, None]):
        def evaluate(self, ctx: EvaluatorContext[_ArmInput, str, None]) -> EvaluationReason:
            matched, missing = _match_facts(ctx.output or "", ctx.inputs.item.expected_facts)
            passed = not missing
            reason = (
                f"Matched all {len(matched)} facts"
                if passed
                else f"Missing expected fact(s): {', '.join(missing)}"
            )
            return EvaluationReason(value=passed, reason=reason)

    rules = load_lens_rules()
    cases: list[Case[_ArmInput, str, None]] = []
    generic_prompt_text, generic_digest = compute_arm_prompt_and_digest(
        None, personas_dir=personas_dir, tasks_dir=tasks_dir
    )

    for item in manifest.items:
        cases.append(
            Case(
                name=f"{item.id}:generic",
                inputs=_ArmInput(
                    item=item,
                    arm="generic",
                    lens="none",
                    rule_id="",
                    system_prompt=generic_prompt_text,
                    prompt_digest=generic_digest,
                ),
            )
        )
        choice = select_lens(item.to_evidence(), rules=rules)
        lens_prompt_text, lens_digest = compute_arm_prompt_and_digest(
            choice, personas_dir=personas_dir, tasks_dir=tasks_dir
        )
        lens_name = choice.lens.value if choice.lens is not None else "none"
        cases.append(
            Case(
                name=f"{item.id}:lens",
                inputs=_ArmInput(
                    item=item,
                    arm="lens",
                    lens=lens_name,
                    rule_id=choice.rule_id,
                    system_prompt=lens_prompt_text,
                    prompt_digest=lens_digest,
                ),
            )
        )

    replies_by_case: dict[str, str] = {}

    def _run_case(arm_input: _ArmInput) -> str:
        response = client.chat(
            arm_input.system_prompt,
            arm_input.item.prompt,
            use_cache=False,
        )
        content = response.content if hasattr(response, "content") else str(response)
        replies_by_case[f"{arm_input.item.id}:{arm_input.arm}"] = content
        return content

    dataset: Dataset[_ArmInput, str, None] = Dataset(
        name="chat_eval",
        cases=cases,
        evaluators=[_FactMatchEvaluator()],
    )
    report = dataset.evaluate_sync(_run_case, max_concurrency=1, progress=False)

    eval_by_name = {case_report.name: case_report for case_report in report.cases}
    rows: list[ChatEvalRow] = []
    for case in cases:
        arm_input = case.inputs
        case_name = f"{arm_input.item.id}:{arm_input.arm}"
        reply = replies_by_case.get(case_name, "")
        matched, missing = _match_facts(reply, arm_input.item.expected_facts)
        eval_case = eval_by_name.get(case_name)
        passed = (
            bool(all(res.value for res in eval_case.assertions.values()))
            if eval_case is not None and eval_case.assertions
            else not missing
        )
        rows.append(
            ChatEvalRow(
                item_id=arm_input.item.id,
                arm=arm_input.arm,
                lens=arm_input.lens,
                rule_id=arm_input.rule_id,
                chat_prompt_digest=arm_input.prompt_digest,
                passed=passed,
                matched_facts=tuple(matched),
                missing_facts=tuple(missing),
            )
        )

    total = len(manifest.items)
    generic_passed = sum(1 for row in rows if row.arm == "generic" and row.passed)
    lens_passed = sum(1 for row in rows if row.arm == "lens" and row.passed)
    generic_rate = generic_passed / total
    lens_rate = lens_passed / total
    verdict = score_threshold_verdict(
        lens_pass_rate=lens_rate,
        generic_pass_rate=generic_rate,
        threshold=manifest.threshold,
    )
    corpus_digest = content_digest(manifest.model_dump(mode="json"))
    return ChatEvalReport(
        corpus_digest=corpus_digest,
        threshold=manifest.threshold,
        items=total,
        generic_pass_rate=generic_rate,
        lens_pass_rate=lens_rate,
        difference=verdict.difference,
        improves=verdict.improves,
        summary=verdict.summary,
        rows=tuple(rows),
    )


__all__ = [
    "ChatEvalCorpus",
    "ChatEvalFinding",
    "ChatEvalItem",
    "ChatEvalReport",
    "ChatEvalRow",
    "ChatEvalThresholdVerdict",
    "compute_arm_prompt_and_digest",
    "default_corpus_path",
    "evaluate_chat_corpus",
    "load_chat_eval_corpus",
    "score_threshold_verdict",
]
