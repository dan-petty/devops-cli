"""The sweep: files one intake candidate for each actionable finding that no issue carries (#3899).

The sweep takes the advisories of the pins (`find_advisories`), and no model decides what a
finding is. A finding is actionable when its severity is critical or high: OSV matched the
pinned version to the affected ranges, so each finding affects its pin. An actionable finding
that no issue carries goes to roadmap intake as one candidate, which ends with the marker
`research-finding: <source id>`. One issue search reads the markers that issues carry, so a second
sweep files nothing again. Intake keeps its duplicate flag: the sweep never drops a candidate and
never closes an issue.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from datetime import date
from typing import Any, Final

from devops_cli.config.constants import (
    CONST_RESEARCH_FINDING_MARKER,
    CONST_SEVERITY_CRITICAL,
    CONST_SEVERITY_HIGH,
    CONST_SEVERITY_ORDER,
)
from devops_cli.config.settings import setting_default
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.security import SecurityError
from devops_cli.github.client import GitHubClient
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.research.advisories import advisory_requests
from devops_cli.research.judge import (
    JudgeLimits,
    JudgeVerdict,
    file_judged_findings,
    judge_limits_from_settings,
    judge_records,
)
from devops_cli.research.models import (
    AdvisoryFinding,
    AdvisoryReport,
    Ecosystem,
    Inventory,
    JudgedSweepEntry,
    ReleaseReport,
    SweepEntry,
    SweepReport,
    SweepResult,
)
from devops_cli.research.sweep_judge import (
    SweepCorpus,
    SweepJudgeMemory,
    SweepJudgeRecord,
    build_judge_records,
)
from devops_cli.research.watch import WatchList
from devops_cli.roadmap.intake.intake import (
    CandidateOutcome,
    Filer,
    NewCandidate,
    Outcome,
    dry_run_intake,
    intake_candidate,
)
from devops_cli.roadmap.intake.intake_model import IntakeModel
from devops_cli.roadmap.pull_form import SUMMARY_MAX_CHARS, summary_length
from devops_cli.roadmap.request_plan import planned_session_read
from devops_cli.roadmap.stores.store import RoadmapStore
from devops_cli.telemetry.instruments import RESEARCH_OPEN_FINDINGS, bounded_label, emit

# The severities that file a candidate. OSV writes them in upper case.
ACTIONABLE_SEVERITIES: Final[frozenset[str]] = frozenset(
    {CONST_SEVERITY_CRITICAL, CONST_SEVERITY_HIGH}
)
_MARKER = re.compile(rf"<!-- {re.escape(CONST_RESEARCH_FINDING_MARKER)}: (\S+) -->")
_OSV_URL: Final[str] = "https://osv.dev/vulnerability/{id}"
_GITHUB_ADVISORY_URL: Final[str] = "https://github.com/advisories/{id}"
_SEVERITY_RANK: Final[dict[str, int]] = {
    severity: index for index, severity in enumerate(CONST_SEVERITY_ORDER)
}


def source_id(finding: AdvisoryFinding) -> str:
    """The id of a finding, which its marker carries: the ecosystem, the package at its pinned
    version, and the advisory. A new pin of the same package, or another advisory, is a new
    finding."""
    component = finding.component
    return f"{component.ecosystem.value}:{component.name}@{component.version}:{finding.advisory_id}"


def _advisory_url(finding: AdvisoryFinding, advisory: str) -> str:
    """The public page of an advisory: GitHub holds the advisories that only its source gave (#3987)."""
    template = _GITHUB_ADVISORY_URL if finding.source == "GitHub" else _OSV_URL
    return template.format(id=advisory)


def finding_marker(finding: AdvisoryFinding) -> str:
    """The marker line that the issue filed from a finding carries. An HTML comment: GitHub does
    not show it, and the issue search finds the text in it."""
    return f"<!-- {CONST_RESEARCH_FINDING_MARKER}: {source_id(finding)} -->"


def carried_source_ids(body: str) -> frozenset[str]:
    """The source id of every finding marker in an issue body."""
    return frozenset(_MARKER.findall(body))


def eol_components_from_report(
    releases: ReleaseReport | None,
) -> frozenset[tuple[Ecosystem | None, str, str]]:
    """Return `(ecosystem, name, version)` keys for components past end-of-life (#3907)."""
    if releases is None:
        return frozenset()
    return frozenset((row.ecosystem, row.name, row.version) for row in releases.eol if row.is_eol)


def is_actionable(
    finding: AdvisoryFinding,
    *,
    eol_components: frozenset[tuple[Ecosystem | None, str, str]] = frozenset(),
) -> bool:
    """Whether the finding files a candidate (critical/high or end-of-life component)."""
    if finding.severity.upper() in ACTIONABLE_SEVERITIES:
        return True
    comp = finding.component
    return (comp.ecosystem, comp.name, comp.version) in eol_components or (
        None,
        comp.name,
        comp.version,
    ) in eol_components


def _title(finding: AdvisoryFinding) -> str:
    """`fix(deps): update <package> for <advisory>`. A summary over the limit of a title names the
    ecosystem in place of the package: the body holds the package."""
    named = f"update {finding.component.name} for {finding.advisory_id}"
    if summary_length(named) > SUMMARY_MAX_CHARS:
        named = f"update {finding.component.ecosystem.value} package for {finding.advisory_id}"
    return f"fix(deps): {named}"


def finding_candidate(finding: AdvisoryFinding) -> NewCandidate:
    """The intake candidate of an actionable finding.

    The body is built from the public fields of the advisory: ids, the OSV URL of each id, the
    package and its pinned version, the affected range and the fixed version. It holds no path
    of the inventory, so no host name or address of the repository reaches a public issue.
    """
    texts = MESSAGES.research
    component = finding.component
    ids = [finding.advisory_id, *finding.aliases]
    fixed = finding.fixed_version or texts.sweep_no_fix
    lines = [
        texts.sweep_body_problem,
        "",
        texts.sweep_body_affected.format(
            name=component.name,
            version=component.version,
            ecosystem=component.ecosystem.value,
            severity=finding.severity,
            advisory=finding.advisory_id,
        ),
        "",
        finding.summary,
        "",
        texts.sweep_body_expected.format(fixed=fixed),
        "",
        texts.sweep_body_advisories,
        *(f"- {advisory}: {_advisory_url(finding, advisory)}" for advisory in ids),
        f"- {texts.sweep_body_range}: {finding.affected_range}",
        "",
        finding_marker(finding),
    ]
    return NewCandidate(title=_title(finding), body="\n".join(lines), filed_by=Filer.AGENT)


def _search_request(repo: str) -> PlannedRequest:
    """The first page of the search that reads the markers, as a dry run lists it."""
    from urllib.parse import urlencode

    from devops_cli.config.defaults import DEFAULT_GH_REST_PER_PAGE

    query = f'"{CONST_RESEARCH_FINDING_MARKER}" in:body is:issue repo:{repo}'
    page = {"q": query, "per_page": DEFAULT_GH_REST_PER_PAGE, "page": 1}
    texts = MESSAGES.research
    return planned_session_read(
        f"/search/issues?{urlencode(page)}",
        texts.sweep_search_target,
        repeat=texts.sweep_search_repeat,
    )


def sweep_dry_run(inventory: Inventory, repo: str, watch: WatchList | None = None) -> SweepReport:
    """What a real sweep of `inventory` requests, listed in order. It makes no request.

    The findings come from OSV and the watch list, so the requests of intake are those for one
    placeholder candidate: a real run makes them for each actionable finding.
    """
    placeholder = NewCandidate(title=MESSAGES.research.sweep_placeholder_title, body="")
    intake = dry_run_intake(repo, new=placeholder)
    planned = [
        *advisory_requests(inventory, watch),
        _search_request(repo),
        *intake.requests,
        *intake.writes,
    ]
    return SweepReport(dry_run=True, requests=[request.line() for request in planned])


def open_findings(findings: Sequence[AdvisoryFinding]) -> dict[str, int]:
    """The findings by severity. Each severity of the scale is a key, with zero when it has no
    finding, so the gauge of a severity that is clean goes back to zero."""
    counted = Counter(finding.severity.upper() for finding in findings)
    scale = {severity: counted.pop(severity, 0) for severity in CONST_SEVERITY_ORDER}
    return {**scale, **dict(sorted(counted.items()))}


def _entry(
    finding: AdvisoryFinding,
    result: SweepResult,
    *,
    issue: int | None = None,
    possible_duplicate: int | None = None,
    reason: str = "",
) -> SweepEntry:
    return SweepEntry(
        source_id=source_id(finding),
        advisory_id=finding.advisory_id,
        name=finding.component.name,
        version=finding.component.version,
        severity=finding.severity,
        result=result,
        issue=issue,
        possible_duplicate=possible_duplicate,
        reason=reason,
    )


def _carriers(repo: str, client: GitHubClient | None) -> dict[str, int]:
    """The lowest issue number that carries each source id, from one issue search over the issues
    of `repo`, open and closed."""
    session_client = client or get_github_session().client
    numbers: defaultdict[str, list[int]] = defaultdict(list)
    for issue in session_client.search_issue_bodies(repo, CONST_RESEARCH_FINDING_MARKER):
        for carried in carried_source_ids(issue.body or ""):
            numbers[carried].append(issue.number)
    return {carried: min(held) for carried, held in numbers.items()}


def _outcome_entry(finding: AdvisoryFinding, outcome: CandidateOutcome) -> SweepEntry:
    decision = outcome.decision
    if decision.outcome is Outcome.SKIP:
        return _entry(
            finding,
            SweepResult.SKIPPED,
            possible_duplicate=decision.possible_duplicate,
            reason=decision.reason,
        )
    result = SweepResult.FILED if outcome.number is not None else SweepResult.PLANNED
    return _entry(
        finding,
        result,
        issue=outcome.number,
        possible_duplicate=decision.possible_duplicate,
    )


def _candidate_sort_key(finding: AdvisoryFinding) -> tuple[int, str, str]:
    rank = _SEVERITY_RANK.get(finding.severity.upper(), len(CONST_SEVERITY_ORDER))
    return (rank, finding.advisory_id, source_id(finding))


def _deduplicated_findings(findings: Sequence[AdvisoryFinding]) -> list[AdvisoryFinding]:
    unique: list[AdvisoryFinding] = []
    seen: set[str] = set()
    for finding in findings:
        identity = source_id(finding)
        if identity in seen:
            continue
        seen.add(identity)
        unique.append(finding)
    return unique


def _validated_candidates(
    findings: Sequence[AdvisoryFinding],
    eol_components: frozenset[tuple[Ecosystem | None, str, str]],
) -> dict[str, NewCandidate]:
    candidates: dict[str, NewCandidate] = {}
    for finding in findings:
        if not is_actionable(finding, eol_components=eol_components):
            continue
        identity = source_id(finding)
        candidate = finding_candidate(finding)
        try:
            candidate.refuse_secrets()
        except SecurityError as exc:
            message = MESSAGES.research.sweep_secret.format(advisory=finding.advisory_id)
            raise SecurityError(message) from exc
        candidates[identity] = candidate
    return candidates


def _file_judged_finding(
    finding: Any,
    rec: SweepJudgeRecord,
    *,
    corpus: SweepCorpus,
    repo: str,
    store: RoadmapStore,
    model: IntakeModel,
    confirm: bool,
) -> int | None:
    """File one kept judged `yes` finding via `file_judged_findings` and return its issue number."""
    filed_number: list[int | None] = []

    def _file_one(candidate: NewCandidate) -> None:
        res = intake_candidate(store, candidate, repo=repo, model=model, confirm=confirm)
        filed_number.append(res.number)

    file_judged_findings([(finding, rec)], corpus, _file_one)
    return filed_number[0] if filed_number else None


def _apply_judge_outcomes(
    outcomes: Sequence[Any],
    *,
    record_by_id: dict[str, SweepJudgeRecord],
    corpus: SweepCorpus,
    memory: SweepJudgeMemory,
    repo: str,
    store: RoadmapStore,
    model: IntakeModel,
    confirm: bool,
    remaining_candidates: int,
) -> tuple[list[JudgedSweepEntry], int, int]:
    """Process each judge outcome: drop bad citations, file or defer `yes` verdicts, update cache."""
    judged_entries: list[JudgedSweepEntry] = []
    dropped = 0
    deferred = 0
    slots_left = remaining_candidates

    for outcome in outcomes:
        rec = record_by_id.get(outcome.record_id)
        if rec is None:
            continue
        finding = outcome.finding
        if finding is None:
            memory.mark_judged(rec.id, rec.text)
            continue
        if not outcome.kept:
            dropped += 1
            memory.mark_judged(rec.id, rec.text)
            judged_entries.append(
                JudgedSweepEntry(
                    record_id=rec.id,
                    verdict=finding.affects_us.value,
                    reason=finding.why,
                    dropped=True,
                )
            )
            continue
        if finding.affects_us == JudgeVerdict.yes:
            if slots_left > 0:
                issue_num = _file_judged_finding(
                    finding,
                    rec,
                    corpus=corpus,
                    repo=repo,
                    store=store,
                    model=model,
                    confirm=confirm,
                )
                slots_left -= 1
                memory.mark_judged(rec.id, rec.text)
                judged_entries.append(
                    JudgedSweepEntry(
                        record_id=rec.id,
                        verdict=finding.affects_us.value,
                        reason=finding.why,
                        issue=issue_num,
                    )
                )
            else:
                deferred += 1
                # Deferred yes findings stay uncached so the next sweep re-judges and files them.
                judged_entries.append(
                    JudgedSweepEntry(
                        record_id=rec.id,
                        verdict=finding.affects_us.value,
                        reason=finding.why,
                        deferred=True,
                    )
                )
            continue

        memory.mark_judged(rec.id, rec.text)
        judged_entries.append(
            JudgedSweepEntry(
                record_id=rec.id,
                verdict=finding.affects_us.value,
                reason=finding.why,
            )
        )

    return judged_entries, dropped, deferred


def _resolve_effective_limits(
    judge_limits: JudgeLimits | None,
    memory: SweepJudgeMemory,
    today: date | None,
) -> JudgeLimits:
    if judge_limits is None:
        from devops_cli.config.settings import load_settings

        base_limits = judge_limits_from_settings(load_settings())
    else:
        base_limits = judge_limits
    return JudgeLimits(
        record_limit=base_limits.record_limit,
        daily_token_limit=base_limits.daily_token_limit,
        tokens_used_today=base_limits.tokens_used_today + memory.tokens_used(today),
    )


def _run_judge_step(
    *,
    unfiled_findings: Sequence[AdvisoryFinding],
    unique_findings: Sequence[AdvisoryFinding],
    releases: ReleaseReport | None,
    inventory: Inventory | None,
    repo: str,
    store: RoadmapStore,
    model: IntakeModel,
    confirm: bool,
    remaining_candidates: int,
    judge_model: Any,
    judge_model_factory: Callable[[], Any] | None,
    judge_limits: JudgeLimits | None,
    judge_memory: SweepJudgeMemory | None,
    rag_search: Callable[[str, int], list[dict[str, Any]]] | None,
    today: date | None,
) -> tuple[list[JudgedSweepEntry], int, int, str, int]:
    """Evaluate new unfiled findings and release records with the research judge (#6569)."""
    all_records = build_judge_records(unfiled_findings, releases)
    if not all_records:
        return [], 0, 0, "", 0

    memory = judge_memory or SweepJudgeMemory()
    new_records = [rec for rec in all_records if not memory.is_judged(rec.id, rec.text)]
    if not new_records:
        return [], 0, 0, "", 0

    resolved_model = (
        judge_model
        if judge_model is not None
        else (judge_model_factory() if judge_model_factory is not None else None)
    )
    if resolved_model is None:
        return [], 0, 0, "", 0

    corpus = SweepCorpus(
        records=all_records,
        inventory=inventory,
        findings=unique_findings,
        search_fn=rag_search,
    )
    effective_limits = _resolve_effective_limits(judge_limits, memory, today)
    judge_report = judge_records(new_records, corpus, resolved_model, limits=effective_limits)
    if judge_report.tokens_used > 0:
        memory.add_tokens(judge_report.tokens_used, today)

    judged_entries, dropped, deferred = _apply_judge_outcomes(
        judge_report.outcomes,
        record_by_id={rec.id: rec for rec in new_records},
        corpus=corpus,
        memory=memory,
        repo=repo,
        store=store,
        model=model,
        confirm=confirm,
        remaining_candidates=remaining_candidates,
    )
    unread = (
        max(0, len(new_records) - len(judge_report.outcomes) - len(judge_report.withheld))
        if judge_report.stop is not None
        else 0
    )
    stop_setting = judge_report.stop.setting if judge_report.stop is not None else ""
    return judged_entries, dropped, unread, stop_setting, deferred


def run_sweep(
    report: AdvisoryReport,
    *,
    repo: str,
    store: RoadmapStore,
    model: IntakeModel,
    confirm: bool,
    client: GitHubClient | None = None,
    releases: ReleaseReport | None = None,
    max_candidates: int | None = None,
    inventory: Inventory | None = None,
    judge_model: Any = None,
    judge_model_factory: Callable[[], Any] | None = None,
    judge_limits: JudgeLimits | None = None,
    judge_memory: SweepJudgeMemory | None = None,
    rag_search: Callable[[str, int], list[dict[str, Any]]] | None = None,
    today: date | None = None,
) -> SweepReport:
    """Sweep the findings of `report`: file each actionable finding that no issue carries.

    A candidate whose text looks like a secret raises `SecurityError` before any request. Intake
    files and places each candidate with `confirm`, and only decides it without. Intake's
    duplicate flag stays on: the entry keeps `possible_duplicate`, and nothing is closed. A write
    that fails stops the sweep, and each issue filed before it carries its marker, so the next
    sweep leaves that finding out. At most `max_candidates` new candidates are filed, ordered by
    severity then advisory id, leaving the rest for the next run (#3908). When `judge_model` or
    `judge_model_factory` is given, new unfiled findings and release records are judged after the
    deterministic rule (#6569).
    """
    limit = (
        int(setting_default("research.max_candidates_per_sweep"))
        if max_candidates is None
        else max_candidates
    )
    eol_components = eol_components_from_report(releases)
    unique = _deduplicated_findings(report.findings)
    candidates = _validated_candidates(unique, eol_components)
    carriers = _carriers(repo, client) if candidates else {}
    entries: list[SweepEntry] = []
    pending: list[AdvisoryFinding] = []
    unfiled_findings: list[AdvisoryFinding] = []
    for finding in unique:
        identity = source_id(finding)
        if identity not in candidates:
            entries.append(_entry(finding, SweepResult.NOT_ACTIONABLE))
            unfiled_findings.append(finding)
        elif identity in carriers:
            entries.append(_entry(finding, SweepResult.FILED_BEFORE, issue=carriers[identity]))
        else:
            pending.append(finding)
    pending.sort(key=_candidate_sort_key)
    selected = pending[:limit]
    deferred = max(0, len(pending) - len(selected))
    for finding in selected:
        outcome = intake_candidate(
            store, candidates[source_id(finding)], repo=repo, model=model, confirm=confirm
        )
        entries.append(_outcome_entry(finding, outcome))

    judged_entries: list[JudgedSweepEntry] = []
    judge_dropped = 0
    judge_unread = 0
    judge_stop_setting = ""
    if judge_model is not None or judge_model_factory is not None:
        (
            judged_entries,
            judge_dropped,
            judge_unread,
            judge_stop_setting,
            judge_deferred,
        ) = _run_judge_step(
            unfiled_findings=unfiled_findings,
            unique_findings=unique,
            releases=releases,
            inventory=inventory,
            repo=repo,
            store=store,
            model=model,
            confirm=confirm,
            remaining_candidates=max(0, limit - len(selected)),
            judge_model=judge_model,
            judge_model_factory=judge_model_factory,
            judge_limits=judge_limits,
            judge_memory=judge_memory,
            rag_search=rag_search,
            today=today,
        )
        deferred += judge_deferred

    return SweepReport(
        entries=entries,
        judged=judged_entries,
        judge_dropped=judge_dropped,
        judge_unread=judge_unread,
        judge_stop_setting=judge_stop_setting,
        open_findings=open_findings(report.findings),
        failed=len(report.failures),
        deferred=deferred,
    )


def record_open_findings(report: SweepReport) -> None:
    """Set the gauge of open findings, one value for each severity."""
    for severity, count in report.open_findings.items():
        emit(RESEARCH_OPEN_FINDINGS, count, {"severity": bounded_label(severity.lower())})


def _judged_digest_lines(report: SweepReport) -> list[str]:
    texts = MESSAGES.research
    lines: list[str] = []
    for judged in report.judged:
        if judged.dropped:
            template = texts.sweep_judged_dropped
        elif judged.deferred:
            template = texts.sweep_judged_deferred
        elif judged.issue is not None:
            template = texts.sweep_judged_filed
        elif judged.verdict == JudgeVerdict.yes.value:
            template = texts.sweep_judged_planned
        else:
            template = texts.sweep_judged_other
        lines.append(
            template.format(
                record_id=judged.record_id,
                verdict=judged.verdict,
                reason=judged.reason,
                number=judged.issue,
            )
        )
    if report.judge_unread:
        lines.append(
            texts.sweep_judge_unread.format(
                count=report.judge_unread,
                setting=report.judge_stop_setting or "research.judge.record_limit",
            )
        )
    return lines


def digest_lines(report: SweepReport) -> list[str]:
    """The digest of a sweep: one line for each finding with its result, then a summary."""
    texts = MESSAGES.research
    if not report.entries and not report.judged and not report.judge_unread:
        return [texts.sweep_none]
    templates = {
        SweepResult.FILED: texts.sweep_filed,
        SweepResult.PLANNED: texts.sweep_planned,
        SweepResult.FILED_BEFORE: texts.sweep_filed_before,
        SweepResult.NOT_ACTIONABLE: texts.sweep_not_actionable,
        SweepResult.SKIPPED: texts.sweep_skipped,
    }
    lines: list[str] = []
    for entry in report.entries:
        line = templates[entry.result].format(
            severity=entry.severity,
            name=entry.name,
            version=entry.version,
            advisory=entry.advisory_id,
            number=entry.issue,
            reason=entry.reason,
        )
        if entry.possible_duplicate is not None:
            line += " " + texts.sweep_possible_duplicate.format(number=entry.possible_duplicate)
        lines.append(line)
    if report.entries:
        counted = Counter(entry.result for entry in report.entries)
        severities = ", ".join(
            f"{severity.lower()} {count}" for severity, count in report.open_findings.items()
        )
        lines.append(
            texts.sweep_summary.format(
                filed=counted[SweepResult.FILED],
                planned=counted[SweepResult.PLANNED],
                before=counted[SweepResult.FILED_BEFORE],
                other=counted[SweepResult.NOT_ACTIONABLE] + counted[SweepResult.SKIPPED],
                severities=severities,
            )
        )
    lines.extend(_judged_digest_lines(report))
    if report.deferred:
        lines.append(texts.sweep_deferred.format(count=report.deferred))
    return lines
