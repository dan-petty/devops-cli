"""`devops roadmap step retitle`: deterministic sweep step for title and issue-form rules (#5507).

Checks open items without a model call or pod:
1. Summary over `SUMMARY_MAX_CHARS` (`title_length`)
2. Unlisted commit type (`unlisted_type`, respecting a person's recent title edit per #4620)
3. Body missing a required section defined in `.github/ISSUE_TEMPLATE/` (`missing_section:<label>`)

Writes `retitle.fault` for items with broken rules, clears `retitle.fault` when clean, writes
`retitle.skipped` on person-edited unlisted titles, and records `RetitleResult` log lines and
telemetry counters.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import yaml

from devops_cli.config.defaults import DEFAULT_ROADMAP_RETITLE_LIMIT
from devops_cli.exceptions.git import (
    GitHubFileNotFoundError,
    GitHubNotAnIssueError,
    GitHubNotFoundError,
    GitHubOperationError,
    GitHubRateLimitError,
)
from devops_cli.roadmap.commit_title import commit_summary, commit_type, unlisted_type
from devops_cli.roadmap.job_result import RoadmapJob, attempt_context, log_job_result
from devops_cli.roadmap.pull_form import SUMMARY_MAX_CHARS, summary_length
from devops_cli.roadmap.retitle import RetitleResult, person_changed_title, skip_hash
from devops_cli.roadmap.stores.store import (
    GitHubState,
    Item,
    RetitleRecordKey,
    RoadmapStore,
    item_of,
    roadmap_issues,
)
from devops_cli.telemetry.instruments import (
    ROADMAP_RETITLE_ERRORS_TOTAL,
    ROADMAP_RETITLE_FAULTS_TOTAL,
    emit,
)

logger = logging.getLogger(__name__)

RULE_TITLE_LENGTH: Final[str] = "title_length"
RULE_UNLISTED_TYPE: Final[str] = "unlisted_type"
RULE_MISSING_SECTION_PREFIX: Final[str] = "missing_section:"

_TEMPLATE_DIR: Final[str] = ".github/ISSUE_TEMPLATE"
_HEADING_RE: Final[re.Pattern[str]] = re.compile(r"^#{2,6}\s+(.+?)\s*$")
_EMPTY_MARKERS: Final[frozenset[str]] = frozenset({"", "_no response_"})


@dataclass(frozen=True)
class RetitleCheckLine:
    """One item's outcome in a `retitle` sweep pass."""

    item: int
    result: RetitleResult
    fault: str | None = None
    reason: str = ""


@dataclass(frozen=True)
class RetitleStepReport:
    """Structured outcome and JSON serializer for `devops roadmap step retitle` (#5507)."""

    repo: str
    status: str = "done"
    lines: tuple[RetitleCheckLine, ...] = ()
    dry_run: bool = False

    def to_json(self) -> str:
        return json.dumps(
            {
                "job": "retitle",
                "repo": self.repo,
                "status": self.status,
                "dry_run": self.dry_run,
                "checked": len(self.lines),
                "lines": [
                    {
                        "item": line.item,
                        "result": line.result.value,
                        "fault": line.fault,
                        "reason": line.reason,
                    }
                    for line in self.lines
                ],
            },
            sort_keys=True,
        )


def dry_run_result(repo: str) -> RetitleStepReport:
    """Return a zero-request dry-run report."""
    return RetitleStepReport(repo=repo, status="dry_run", dry_run=True)


def parse_faults(raw: str | None) -> tuple[str, ...]:
    """Split a recorded `retitle.fault` string into rule tokens."""
    if not raw:
        return ()
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def has_title_fault(raw: str | None) -> bool:
    """True when `retitle.fault` names a title rule (`title_length` or `unlisted_type`)."""
    return any(part in {RULE_TITLE_LENGTH, RULE_UNLISTED_TYPE} for part in parse_faults(raw))


def _required_labels_from_yaml(text: str) -> tuple[str, ...]:
    try:
        parsed: Any = yaml.safe_load(text)
    except yaml.YAMLError:
        return ()
    if not isinstance(parsed, dict):
        return ()
    body = parsed.get("body")
    if not isinstance(body, list):
        return ()
    labels: list[str] = []
    for entry in body:
        if not isinstance(entry, dict):
            continue
        validations = entry.get("validations")
        if not isinstance(validations, dict) or validations.get("required") is not True:
            continue
        attrs = entry.get("attributes")
        if isinstance(attrs, dict) and isinstance(attrs.get("label"), str):
            label = attrs["label"].strip()
            if label:
                labels.append(label)
    return tuple(labels)


def _forms_from_directory(template_dir: Path) -> tuple[tuple[str, ...], ...]:
    if not template_dir.is_dir():
        return ()
    forms: list[tuple[str, ...]] = []
    for path in sorted(template_dir.iterdir()):
        if path.suffix not in {".yml", ".yaml"} or path.name == "config.yml" or not path.is_file():
            continue
        required = _required_labels_from_yaml(path.read_text(encoding="utf-8"))
        if required:
            forms.append(required)
    return tuple(forms)


def _forms_from_store(store: RoadmapStore, _repo: str) -> tuple[tuple[str, ...], ...]:
    try:
        files = store.repository_files(_TEMPLATE_DIR)
    except GitHubFileNotFoundError, GitHubNotFoundError, AttributeError:
        return ()
    forms: list[tuple[str, ...]] = []
    for path in files:
        name = Path(path).name
        if not name.endswith((".yml", ".yaml")) or name == "config.yml":
            continue
        try:
            content = store.repository_file(path)
        except GitHubFileNotFoundError, GitHubNotFoundError:
            continue
        required = _required_labels_from_yaml(content)
        if required:
            forms.append(required)
    return tuple(forms)


def _body_sections(body: str) -> dict[str, str]:
    sections: dict[str, str] = {}
    current_label: str | None = None
    buf: list[str] = []
    for line in body.splitlines():
        match = _HEADING_RE.match(line.strip())
        if match:
            if current_label is not None:
                sections[current_label.casefold()] = "\n".join(buf).strip()
            current_label = match.group(1)
            buf = []
        elif current_label is not None:
            buf.append(line)
    if current_label is not None:
        sections[current_label.casefold()] = "\n".join(buf).strip()
    return sections


def _missing_sections(body: str, forms: Sequence[Sequence[str]]) -> tuple[str, ...]:
    """Return missing required sections from the closest-matching form, or () if one passes."""
    if not forms:
        return ()
    present = _body_sections(body)
    best_missing: tuple[str, ...] | None = None
    for form in forms:
        missing = tuple(
            label
            for label in form
            if present.get(label.casefold(), "").casefold() in _EMPTY_MARKERS
        )
        if not missing:
            return ()
        if best_missing is None or len(missing) < len(best_missing):
            best_missing = missing
    return best_missing or ()


def _title_faults(title: str) -> list[str]:
    faults: list[str] = []
    unlisted = unlisted_type(title) is not None
    if unlisted:
        faults.append(RULE_UNLISTED_TYPE)
    if (commit_type(title) is not None or unlisted) and summary_length(
        commit_summary(title)
    ) > SUMMARY_MAX_CHARS:
        faults.append(RULE_TITLE_LENGTH)
    return faults


def _already_checked_or_skipped(item: Item) -> bool:
    digest = skip_hash(item)
    return (
        item.job_record.get(RetitleRecordKey.SKIPPED) == digest
        or item.job_record.get(RetitleRecordKey.CHECKED) == digest
    )


def _evaluate_item(
    store: RoadmapStore,
    repo: str,
    item: Item,
    forms: Sequence[Sequence[str]],
) -> RetitleCheckLine:
    digest = skip_hash(item)
    t_faults = _title_faults(item.title)
    if t_faults:
        comments = store.comments_on(item.number)
        renamed_at = store.last_renamed_at(item.number)
        if person_changed_title(comments, renamed_at):
            store.set_marks(
                item,
                {
                    RetitleRecordKey.SKIPPED: digest,
                    RetitleRecordKey.CHECKED: digest,
                    RetitleRecordKey.FAULT: None,
                },
            )
            log_job_result(RoadmapJob.RETITLE, repo, item.number, RetitleResult.SKIPPED.value)
            return RetitleCheckLine(
                item=item.number, result=RetitleResult.SKIPPED, reason="person_edit"
            )

    missing = _missing_sections(item.body, forms)
    faults = [*t_faults, *(f"{RULE_MISSING_SECTION_PREFIX}{label}" for label in missing)]
    if faults:
        fault_str = ",".join(faults)
        store.set_marks(
            item,
            {
                RetitleRecordKey.FAULT: fault_str,
                RetitleRecordKey.CHECKED: digest,
            },
        )
        emit(ROADMAP_RETITLE_FAULTS_TOTAL, 1, {"repo": repo, "rule": faults[0]})
        log_job_result(RoadmapJob.RETITLE, repo, item.number, RetitleResult.FAULT.value)
        return RetitleCheckLine(item=item.number, result=RetitleResult.FAULT, fault=fault_str)

    marks: dict[RetitleRecordKey, str | None] = {RetitleRecordKey.CHECKED: digest}
    if item.job_record.get(RetitleRecordKey.FAULT) is not None:
        marks[RetitleRecordKey.FAULT] = None
    store.set_marks(item, marks)
    log_job_result(RoadmapJob.RETITLE, repo, item.number, RetitleResult.CLEAR.value)
    return RetitleCheckLine(item=item.number, result=RetitleResult.CLEAR)


def run_retitle_step(
    store: RoadmapStore,
    *,
    repo: str,
    item_number: int | None = None,
    limit: int | None = None,
    template_dir: Path | None = None,
    required_sections_by_form: Sequence[Sequence[str]] | None = None,
    dry_run: bool = False,
) -> RetitleStepReport:
    """Run one deterministic `retitle` sweep pass with no model call and no pod (#5507)."""
    if dry_run:
        return dry_run_result(repo)

    cap = DEFAULT_ROADMAP_RETITLE_LIMIT if limit is None else limit
    lines: list[RetitleCheckLine] = []
    try:
        raw_open = (
            [
                item_of(issue)
                for issue in roadmap_issues(store.issues())
                if issue.state is GitHubState.OPEN
            ]
            if hasattr(store, "issues")
            else store.open_items()
        )
        items = sorted(
            (
                item
                for item in raw_open
                if item_number in (None, item.number)
                and (item_number is not None or not _already_checked_or_skipped(item))
            ),
            key=lambda item: item.number,
        )
        forms = (
            tuple(tuple(s) for s in required_sections_by_form)
            if required_sections_by_form is not None
            else (
                _forms_from_directory(template_dir)
                if template_dir is not None
                else _forms_from_store(store, repo)
            )
        )
        for item in items[:cap]:
            with attempt_context():
                try:
                    lines.append(_evaluate_item(store, repo, item, forms))
                except GitHubNotAnIssueError as gone:
                    gone.require_issue(item.number)
                    continue
    except GitHubRateLimitError, GitHubOperationError:
        emit(ROADMAP_RETITLE_ERRORS_TOTAL, 1, {"repo": repo})
        raise
    except Exception:
        emit(ROADMAP_RETITLE_ERRORS_TOTAL, 1, {"repo": repo})
        raise

    return RetitleStepReport(repo=repo, status="done", lines=tuple(lines))


__all__ = [
    "RULE_MISSING_SECTION_PREFIX",
    "RULE_TITLE_LENGTH",
    "RULE_UNLISTED_TYPE",
    "RetitleCheckLine",
    "RetitleStepReport",
    "dry_run_result",
    "has_title_fault",
    "parse_faults",
    "run_retitle_step",
]
