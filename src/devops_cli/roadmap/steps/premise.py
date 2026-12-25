"""The triage premise step: rules-first premise judgment via GitHub API with zero clones (#5508).

Judges open `status/new` items holding a `priority/*` label when no `premise.verdict` is recorded
for the current outside hash (`body_hashes`). Runs at most `CONST_ROADMAP_PREMISE_CAP` (5) items per
pass through `RoadmapStore` without cloning, evaluates deterministic rules before Jev (`premise.verdict`
decision point), runs one mechanical repair attempt when fixable before recording `premise_reject`,
and sends no close request. Starts in `mode="plan"` until 30 shadow cases are confirmed.
"""

from __future__ import annotations

import ast
import json
import logging
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal

from pydantic_ai.models.decision import NoulQuestion

from devops_cli.config.constants import (
    CONST_ROADMAP_DECISION_POINT_FIT_MIN_CASES,
    CONST_ROADMAP_PREMISE_CAP,
)
from devops_cli.exceptions.git import GitHubFileNotFoundError
from devops_cli.roadmap.body_hash import body_hashes, issue_references, text_of_a_person
from devops_cli.roadmap.claim import claim_labels
from devops_cli.roadmap.decision_point import (
    DecisionPoint,
    Mode,
    Resolver,
)
from devops_cli.roadmap.decision_step import (
    FAILED,
    Band,
    band_of,
    decide,
    probabilities_of,
)
from devops_cli.roadmap.phase import has_person_cause
from devops_cli.roadmap.stores.store import (
    CloseReason,
    GitHubState,
    Item,
    PremiseRecordKey,
)
from devops_cli.telemetry.instruments import (
    ROADMAP_PERSON_CAUSE_INFLOW_TOTAL,
    emit,
    prime_counter,
)

if TYPE_CHECKING:
    from pydantic_ai.models.decision import DecisionModel

    from devops_cli.config.defaults import RowMode
    from devops_cli.config.settings import Settings
    from devops_cli.roadmap.stores.store import RoadmapStore

logger = logging.getLogger(__name__)

CUTS_FILE: Final[Path] = Path(__file__).with_name("premise_cuts.json")
QUESTION: Final[str] = "premise_false"
_INSTRUCTIONS: Final[str] = (
    "Does the issue state a false premise about the repository's files, symbols, or dependencies?"
)
_STATUS_NEW_LABEL: Final[str] = "status/new"
_DEP_HEADING_RE: Final[re.Pattern[str]] = re.compile(
    r"(?ims)^###\s+Dependencies\b.*?(?=^#{1,3}\s+|\Z)"
)
_FIELD_REF_RE: Final[re.Pattern[str]] = re.compile(r"\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b")
_ABSENCE_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:defines?\s+no|does\s+not\s+define|do\s+not\s+define|has\s+no|have\s+no|lacks?|"
    r"is\s+absent|are\s+absent)\b",
    re.IGNORECASE,
)
_PY_PATH_RE: Final[re.Pattern[str]] = re.compile(r"`([A-Za-z0-9_./-]+\.py)`")
_PERSON_CAUSE_PREMISE_REJECT: Final[str] = "premise_reject"
SHADOW_CASE_TARGET: Final[int] = CONST_ROADMAP_DECISION_POINT_FIT_MIN_CASES


@dataclass(frozen=True)
class PremiseRuleResult:
    """Deterministic premise rule outcome (#5508)."""

    verdict: Literal["pass", "reject"]
    rule: str
    reason: str
    repairable: bool = False
    repaired_body: str | None = None


@dataclass(frozen=True)
class PremiseEvidence:
    """Bounded digest handed to the `premise.verdict` decision point."""

    title: str
    outside_hash: str
    rule: PremiseRuleResult


@dataclass(frozen=True)
class PremiseDecisionOutcome:
    """Authoritative decision band alongside optional Jev shadow observation."""

    band: Band
    resolver: Resolver
    shadow_band: Band | None = None
    rule: str = "none"


@dataclass(frozen=True)
class PremiseLineResult:
    """One JSON result line for an evaluated item (#5508)."""

    number: int
    verdict: Literal["pass", "reject"]
    rule: str
    repaired: bool = False
    cause: str | None = None
    shadow_band: str | None = None
    reason: str = ""

    def to_dict(self) -> dict[str, object]:
        """Serialize item result."""
        payload: dict[str, object] = {
            "item": self.number,
            "verdict": self.verdict,
            "rule": self.rule,
            "repaired": self.repaired,
        }
        if self.cause is not None:
            payload["cause"] = self.cause
        if self.shadow_band is not None:
            payload["shadow_band"] = self.shadow_band
        if self.reason:
            payload["reason"] = self.reason
        return payload


@dataclass(frozen=True)
class PremiseRunSummary:
    """Output summary emitted by `devops roadmap step premise` (#5508)."""

    repo: str
    mode: str
    dry_run: bool = False
    lines: tuple[PremiseLineResult, ...] = ()

    def to_json_lines(self) -> str:
        """Render one JSON object per evaluated item, or a single summary line when empty."""
        if not self.lines:
            return json.dumps(
                {
                    "job": "premise",
                    "repo": self.repo,
                    "mode": self.mode,
                    "dry_run": self.dry_run,
                    "evaluated": 0,
                }
            )
        return "\n".join(
            json.dumps(
                {
                    "job": "premise",
                    "repo": self.repo,
                    "mode": self.mode,
                    "dry_run": self.dry_run,
                    **line.to_dict(),
                }
            )
            for line in self.lines
        )


def dry_run_result(repo: str, *, mode: RowMode = "plan") -> PremiseRunSummary:
    """Return an offline `--dry-run` summary making no GitHub calls."""
    return PremiseRunSummary(repo=repo, mode=mode, dry_run=True, lines=())


def is_premise_due(item: Item, *, outside_hash: str | None = None) -> bool:
    """Return True when `item` is eligible for triage premise evaluation (#5508).

    Requires: open non-tracker item with `status/new`, a `priority/*` label, no claim or
    person cause, and no recorded `premise.verdict` matching the current outside hash.
    """
    if item.state is not GitHubState.OPEN or item.is_tracker or item.is_task:
        return False
    if claim_labels(item.labels) or has_person_cause(item):
        return False
    has_status_new = _STATUS_NEW_LABEL in item.labels or (item.status or "").casefold() == "new"
    has_priority = item.priority is not None or any(
        lbl.startswith("priority/") for lbl in item.labels
    )
    if not (has_status_new and has_priority):
        return False
    computed = outside_hash if outside_hash is not None else body_hashes(item.body)[0]
    recorded_verdict = item.job_record.get(PremiseRecordKey.VERDICT)
    recorded_hash = item.job_record.get(PremiseRecordKey.BODY_HASH)
    return not (recorded_verdict is not None and recorded_hash == computed)


def _dependencies_section_numbers(body: str) -> tuple[int, ...]:
    """Return unique `#N` references inside the `### Dependencies` section of `body`."""
    match = _DEP_HEADING_RE.search(text_of_a_person(body))
    if match is None:
        return ()
    return issue_references(match.group(0))


def _remove_dependency_numbers(body: str, targets: set[int]) -> str:
    """Mechanically remove resolved `#N` items from `### Dependencies`."""

    def _rewrite_block(match: re.Match[str]) -> str:
        lines = match.group(0).splitlines()
        kept: list[str] = [lines[0]]
        for line in lines[1:]:
            refs = set(issue_references(line))
            if refs and refs <= targets:
                continue
            cleaned = line
            for num in sorted(targets, reverse=True):
                cleaned = re.sub(rf"(?<![\w/#])#{num}\b[,;\s]*", "", cleaned).strip()
            if cleaned and cleaned not in {"-", "*"}:
                kept.append(cleaned)
        if len([ln for ln in kept[1:] if ln.strip()]) == 0:
            return f"{lines[0]}\n\nNone\n\n"
        return "\n".join(kept) + "\n\n"

    return _DEP_HEADING_RE.sub(_rewrite_block, body, count=1)


def _class_member_names(node: ast.ClassDef) -> Iterator[str]:
    """Yield declared attribute and method names on `node`."""
    for stmt in node.body:
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            yield stmt.target.id
        elif isinstance(stmt, ast.Assign):
            yield from (tgt.id for tgt in stmt.targets if isinstance(tgt, ast.Name))
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield stmt.name


def _class_has_field(source_text: str, class_name: str, field_name: str) -> bool:
    """Return True if Python `source_text` defines attribute or method `field_name` on `class_name`."""
    try:
        tree = ast.parse(source_text)
    except SyntaxError:
        return False
    classes = (n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and n.name == class_name)
    return any(field_name in _class_member_names(cls_node) for cls_node in classes)


def _find_present_field(store: RoadmapStore, outside: str) -> tuple[str, str, str] | None:
    """Check lines claiming a `Class.field` absence against repository files on `store`."""
    py_paths = _PY_PATH_RE.findall(outside)
    if not py_paths:
        try:
            py_paths = [p for p in store.repository_files("src/devops_cli") if p.endswith(".py")][
                :10
            ]
        except GitHubFileNotFoundError:
            py_paths = []
    if not py_paths:
        return None
    for line in outside.splitlines():
        if not _ABSENCE_RE.search(line):
            continue
        for cls_name, fld_name in _FIELD_REF_RE.findall(line):
            for rel_path in py_paths:
                try:
                    content = store.repository_file(rel_path)
                except GitHubFileNotFoundError:
                    continue
                if _class_has_field(content, cls_name, fld_name):
                    return cls_name, fld_name, rel_path
    return None


def resolve_premise_rule(store: RoadmapStore, item: Item) -> PremiseRuleResult:
    """Evaluate deterministic premise rules over `item` using GitHub API reads only (#5508)."""
    outside = text_of_a_person(item.body).strip()
    if not outside:
        return PremiseRuleResult(
            verdict="reject",
            rule="empty_body",
            reason="Issue body outside job marker blocks is empty.",
            repairable=False,
        )

    dep_nums = _dependencies_section_numbers(item.body)
    blocked_ids = set(store.blocked_by(item.number))
    if item.number in dep_nums or item.number in blocked_ids:
        return PremiseRuleResult(
            verdict="reject",
            rule="self_dependency",
            reason=f"Issue lists itself (#{item.number}) as a dependency.",
            repairable=True,
            repaired_body=_remove_dependency_numbers(item.body, {item.number}),
        )

    for dep_num in dep_nums:
        dep_issue = store.issue(dep_num)
        if dep_issue is not None and dep_issue.state is GitHubState.CLOSED:
            if dep_issue.state_reason == CloseReason.NOT_PLANNED:
                return PremiseRuleResult(
                    verdict="reject",
                    rule="closed_dependency_not_planned",
                    reason=f"Dependency #{dep_num} closed as not planned.",
                    repairable=False,
                )
            return PremiseRuleResult(
                verdict="reject",
                rule="closed_dependency_completed",
                reason=f"Dependency #{dep_num} is already closed.",
                repairable=True,
                repaired_body=_remove_dependency_numbers(item.body, {dep_num}),
            )

    present = _find_present_field(store, outside)
    if present is not None:
        cls_name, fld_name, rel_path = present
        return PremiseRuleResult(
            verdict="reject",
            rule="field_present",
            reason=f"`{cls_name}` defines field `{fld_name}` in `{rel_path}`.",
            repairable=False,
        )

    return PremiseRuleResult(
        verdict="pass",
        rule="none",
        reason="No proven rule rejected the premise.",
        repairable=False,
    )


def premise_verdict_rule(state: Mapping[str, Any]) -> Band | None:
    """Return `Band.REVIEW` when a proven rule rejected the premise, else None (#5508)."""
    if state.get("rule_verdict") == "reject":
        return Band.REVIEW
    return None


def _evidence_dict(evidence: PremiseEvidence) -> dict[str, Any]:
    return {
        "rule_verdict": evidence.rule.verdict,
        "rule": evidence.rule.rule,
        "reason": evidence.rule.reason[:256],
        "title": evidence.title[:160],
    }


PREMISE_VERDICT: Final[DecisionPoint[PremiseEvidence]] = DecisionPoint(
    name="premise.verdict",
    questions={QUESTION: NoulQuestion(instructions=_INSTRUCTIONS)},
    evidence=_evidence_dict,
    bands={
        Band.CONTINUE: "Allow the item to proceed.",
        Band.REVIEW: "Flag a likely false premise without closing.",
        Band.FLAG: "Flag a proven false premise without closing.",
    },
    cuts=CUTS_FILE,
    rule=premise_verdict_rule,
    requires_fit_bar=True,
)


def evaluate_premise_decision(
    point: DecisionPoint[PremiseEvidence],
    *,
    rule_result: PremiseRuleResult,
    settings: Settings,
    model: DecisionModel[Any] | None = None,
    subject: object = "",
) -> PremiseDecisionOutcome:
    """Resolve `premise.verdict`: return proven rule band first; query Jev in shadow (#5508)."""
    ev = PremiseEvidence(title="", outside_hash="", rule=rule_result)
    state = point.evidence(ev)
    rule_band = point.rule(state) if point.rule is not None else None
    raw_mode = settings.roadmap.decisions.get(point.name, Mode.OFF)
    mode = Mode(raw_mode)

    shadow_band: Band | None = None
    model_name = settings.ai.decision_model if point.asks_model else ""
    if mode is not Mode.OFF and (model is not None or model_name):
        try:
            req = point.request(state)
            response = decide(
                req,
                model=model,
                model_name=model_name or (model.model_name if model else ""),
                settings=settings,
                timeout=point.timeout,
                output_type=point.output_type,
            )
            answers = probabilities_of(response)
            shadow_band = band_of(answers, point.thresholds().cuts)
            logger.info(
                "premise.verdict shadow subject=%s rule_band=%s jev_band=%s answers=%s",
                subject,
                rule_band.value if rule_band else "none",
                shadow_band.value,
                answers,
            )
        except FAILED as exc:
            logger.warning("premise.verdict shadow failed for %s: %s", subject, exc)

    if rule_band is not None:
        return PremiseDecisionOutcome(
            band=rule_band,
            resolver=Resolver.RULE,
            shadow_band=shadow_band,
            rule=rule_result.rule,
        )
    if mode is Mode.ON and shadow_band is not None:
        return PremiseDecisionOutcome(
            band=shadow_band,
            resolver=Resolver.MODEL,
            shadow_band=shadow_band,
            rule=rule_result.rule,
        )
    return PremiseDecisionOutcome(
        band=Band.CONTINUE,
        resolver=Resolver.RULE,
        shadow_band=shadow_band,
        rule=rule_result.rule,
    )


def _try_repair_once(
    store: RoadmapStore,
    item: Item,
    initial: PremiseRuleResult,
    outside_hash: str,
) -> tuple[PremiseRuleResult, str | None, bool]:
    """Run fixable check and at most one repair before recording `premise_reject` (#5508)."""
    if (
        not initial.repairable
        or initial.repaired_body is None
        or item.job_record.get(PremiseRecordKey.REPAIRED) == outside_hash
    ):
        return initial, None, False

    repaired_item = item.model_copy(update={"body": initial.repaired_body})
    rechecked = resolve_premise_rule(store, repaired_item)
    return rechecked, initial.repaired_body, True


def _prime_inflow_series(repo: str, active_mode: RowMode, dry_run: bool) -> None:
    """Start the zero person cause inflow series of a round that can emit a cause (#9153).

    A round in mode `plan`, `off` or dry run emits no cause, so it starts no series.
    """
    if active_mode == "on" and not dry_run:
        prime_counter(
            ROADMAP_PERSON_CAUSE_INFLOW_TOTAL,
            [{"repo": repo, "cause": _PERSON_CAUSE_PREMISE_REJECT}],
        )


def _fresh_due_items(store: RoadmapStore, limit: int) -> Iterator[Item]:
    """The first `limit` due items of the listing, each read from GitHub again just before its
    verdict and left out when it is no longer due. The listing can be as old as the start of an
    intake pass, and a repair writes the whole body, so an old record would undo the edit of a
    person (#11348)."""
    due = [it for it in store.open_items() if is_premise_due(it)][: max(0, limit)]
    for listed in due:
        # Fresh read: keep the whole body that a repair or a person wrote.
        item = store.item(listed.number, fresh=True)
        if item is not None and is_premise_due(item):
            yield item


def run_premise(
    store: RoadmapStore,
    *,
    repo: str,
    mode: RowMode | None = None,
    limit: int = CONST_ROADMAP_PREMISE_CAP,
    settings: Settings | None = None,
    decision_model: DecisionModel[Any] | None = None,
    dry_run: bool = False,
    now: datetime | None = None,
) -> PremiseRunSummary:
    """Judge up to `limit` due `status/new` items via GitHub API without cloning (#5508)."""
    from devops_cli.config.settings import load_settings

    active_settings = settings or load_settings()
    active_mode: RowMode = mode or active_settings.roadmap.premise.mode
    if active_mode == "off":
        return PremiseRunSummary(repo=repo, mode=active_mode, dry_run=dry_run, lines=())

    _prime_inflow_series(repo, active_mode, dry_run)

    timestamp = (now or datetime.now(UTC)).isoformat()
    results: list[PremiseLineResult] = []

    for item in _fresh_due_items(store, limit):
        outside_hash, _ = body_hashes(item.body)
        initial = resolve_premise_rule(store, item)
        repaired = False
        body_to_write: str | None = None
        effective = initial

        if initial.verdict == "reject":
            rechecked, new_body, did_repair = _try_repair_once(store, item, initial, outside_hash)
            if did_repair and new_body is not None:
                repaired = True
                body_to_write = new_body
                effective = rechecked
                outside_hash, _ = body_hashes(new_body)

        decision = evaluate_premise_decision(
            PREMISE_VERDICT,
            rule_result=effective,
            settings=active_settings,
            model=decision_model,
            subject=f"{repo}#{item.number}",
        )
        verdict: Literal["pass", "reject"] = (
            "reject"
            if effective.verdict == "reject" or decision.band is not Band.CONTINUE
            else "pass"
        )
        cause: str | None = None
        if verdict == "reject" and active_mode == "on":
            cause = _PERSON_CAUSE_PREMISE_REJECT

        if not dry_run:
            marks: dict[Any, str | int | None] = {
                PremiseRecordKey.VERDICT: verdict,
                PremiseRecordKey.RULE: initial.rule
                if repaired and verdict == "pass"
                else effective.rule,
                PremiseRecordKey.AT: timestamp,
                PremiseRecordKey.BODY_HASH: outside_hash,
            }
            if repaired:
                marks[PremiseRecordKey.REPAIRED] = "true"
            if cause is not None:
                marks[PremiseRecordKey.CAUSE] = cause
            store.set_marks(item, marks, body=body_to_write)
            if cause is not None:
                emit(ROADMAP_PERSON_CAUSE_INFLOW_TOTAL, 1, {"repo": repo, "cause": cause})

        results.append(
            PremiseLineResult(
                number=item.number,
                verdict=verdict,
                rule=initial.rule if repaired and verdict == "pass" else effective.rule,
                repaired=repaired,
                cause=cause,
                shadow_band=decision.shadow_band.value if decision.shadow_band else None,
                reason=effective.reason,
            )
        )

    return PremiseRunSummary(
        repo=repo,
        mode=active_mode,
        dry_run=dry_run,
        lines=tuple(results),
    )


__all__ = [
    "CUTS_FILE",
    "PREMISE_VERDICT",
    "QUESTION",
    "SHADOW_CASE_TARGET",
    "PremiseDecisionOutcome",
    "PremiseEvidence",
    "PremiseLineResult",
    "PremiseRuleResult",
    "PremiseRunSummary",
    "dry_run_result",
    "evaluate_premise_decision",
    "is_premise_due",
    "premise_verdict_rule",
    "resolve_premise_rule",
    "run_premise",
]
