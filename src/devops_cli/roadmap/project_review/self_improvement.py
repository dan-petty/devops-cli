"""Workflow grades, tool friction, intervention effects, owner decisions, and limits (#5219)."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final

from pydantic import BaseModel, JsonValue

from devops_cli.config.settings import Settings
from devops_cli.docs.generator import extract_schema_bounds
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.http.egress import EgressLevel, configured_level
from devops_cli.models.prometheus import PrometheusQueryResult
from devops_cli.roadmap.job_grade import GradeWindow, JobGrade
from devops_cli.roadmap.job_grade_report import build_grade_report, plan_grade_queries
from devops_cli.roadmap.job_result import LINE_PREFIX
from devops_cli.roadmap.project_review.catalog import ReaderKind, namespaces_value, utc_text
from devops_cli.roadmap.project_review.closing_commit import (
    ClosingCommitRecord,
    ItemReleaseInfo,
    commits_matching_globs,
    extract_closing_items,
    resolve_item_release,
)
from devops_cli.roadmap.project_review.data import (
    ProjectNamespaces,
    ReviewData,
    ReviewWindow,
    SelfImprovementReview,
)
from devops_cli.roadmap.project_review.effect_rows import (
    EffectRow,
    StoreObjectGetter,
    UsageErrorRecord,
    evaluate_job_efficiency_compare,
    evaluate_job_grade_compare,
    evaluate_tool_error_compare,
    evaluate_usage_key_check,
    evaluate_usage_rate_compare,
    finalize_effect_rows,
    load_earlier_review_data,
)
from devops_cli.roadmap.project_review.item_ranges import ItemRangePlan, compute_item_range
from devops_cli.roadmap.project_review.readers import Reads, study_lines
from devops_cli.roadmap.project_review.signal_links import (
    SignalLinksCollection,
    collect_signal_links,
)
from devops_cli.roadmap.project_review.window import Tag
from devops_cli.roadmap.stores.listing_snapshot import ListingSnapshot
from devops_cli.roadmap.version_compare import VersionAttempt, read_result_lines
from devops_cli.telemetry.usage_error_report import (
    USAGE_ERRORS_LOGQL,
    UsageSource,
    build_usage_error_report,
)

CHANGES_PATH_GLOBS: Final[tuple[str, ...]] = (
    "k8s/devops/configmap.example.yaml",
    "k8s/**/values*.yaml",
    "docs/adr/*.md",
    "AGENTS.md",
    "CLAUDE.md",
    ".agents/skills/**",
    ".claude/**",
    "docs/SELF_IMPROVEMENT.md",
    "src/devops_cli/roadmap/job_result.py",
    "src/devops_cli/roadmap/failure.py",
    "src/devops_cli/roadmap/**/*.py",
)
# The changes of the resourceVersion of the Service ConfigMap: the info gauge is always 1, so its
# changes are always 0 (#10907). The intersection with the namespaces of the review reads the
# ConfigMap only in the review of the repository that owns namespace `devops` (#10855).
_CONFIGMAP_CHANGES_QUERY: Final = (
    'max(changes(kube_configmap_metadata_resource_version{namespace="devops", '
    'namespace=~"{namespaces}", configmap="devops-cli-config"}[{range}]))'
)
# The namespaces of a caller that gives none: the review reads no ConfigMap.
_NO_NAMESPACE: Final = ProjectNamespaces()
_PROM_LOWEST_TS_QUERY: Final = "prometheus_tsdb_lowest_timestamp_seconds"
_LOKI_RETENTION_PROBE_QUERY: Final = 'sum(count_over_time({namespace="devops"} |~ "." [1h]))'
_RETENTION_DAYS: Final[int] = 30
_RETENTION_GRACE: Final[timedelta] = timedelta(hours=1)
_FAILURE_CANDIDATE_MIN: Final[int] = 5
_EFFICIENCY_MIN_GRADE: Final[int] = 80
_DEFAULT_LIMIT_MODEL_PREFIX: Final = "roadmap"


@dataclass(frozen=True)
class ProbeResult:
    """The measurements of the self-improvement probes and the error entry of each failed read
    (#10908)."""

    prom_lowest_ts: datetime | None = None
    configmap_changes: int | None = None
    loki_probe_ok: float | None = None
    errors: list[dict[str, JsonValue]] = field(default_factory=list)


LokiMetricsFn = Callable[[list[str], str, str], list[PrometheusQueryResult]]
PrometheusQueryFn = Callable[[str, EgressLevel, str, datetime], PrometheusQueryResult]
ResultLinesFn = Callable[
    [str, datetime, datetime, RepoRef | None, str | None], list[VersionAttempt]
]
UsageRecordsFn = Callable[[str, datetime, datetime], list[UsageErrorRecord]]


def collect_config_limits(
    settings: Settings,
    *,
    live_config: Mapping[str, Any] | None = None,
) -> list[dict[str, JsonValue]]:
    """Read roadmap limits, defaults, live values, factors, and bounds from settings models."""
    rows: list[dict[str, JsonValue]] = []

    def _walk(model_obj: BaseModel, prefix: str) -> None:
        schema = type(model_obj).model_json_schema()
        props: dict[str, Any] = schema.get("properties", {})
        for field_name, field_info in type(model_obj).model_fields.items():
            val = getattr(model_obj, field_name)
            dotted = f"{prefix}.{field_name}"
            if isinstance(val, BaseModel):
                _walk(val, dotted)
                continue
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                continue
            default_val = field_info.default
            if isinstance(default_val, bool) or not isinstance(default_val, (int, float)):
                continue
            live_val: Any = (live_config or {}).get(dotted, val)
            if isinstance(live_val, bool) or not isinstance(live_val, (int, float)):
                live_val = val
            factor = (
                round(float(live_val) / float(default_val), 2)
                if float(default_val) != 0.0
                else None
            )
            prop = props.get(field_name, {})
            bound = extract_schema_bounds(prop)
            rows.append(
                {
                    "setting": dotted,
                    "live": live_val,
                    "default": default_val,
                    "factor": factor,
                    "bound": bound or "-",
                }
            )

    _walk(settings.roadmap, _DEFAULT_LIMIT_MODEL_PREFIX)
    return rows


def planned_self_improvement(
    window_range: str,
    settings: Settings,
    repo: str,
    *,
    namespaces: str | None = None,
    previous_window_available: bool = True,
) -> list[PlannedRequest]:
    """Build exact dry-run requests for `self_improvement` (0 GitHub issue searches) (#5219).
    `namespaces` is the value of `{namespaces}` of the dry run, else its named placeholder."""
    namespaces_text = namespaces if namespaces is not None else namespaces_value(())
    repo_ref: RepoRef | None = None
    if not repo.startswith("<") and "/" in repo:
        repo_ref = RepoRef(repo)
    planned: list[PlannedRequest] = []
    for query in plan_grade_queries(
        GradeWindow.D7,
        repo_ref,
        by_model=True,
        by_effort=True,
        window_range=window_range,
    ):
        planned.append(
            PlannedRequest(
                method="loki",
                target=f"self_improvement.grades ({query.kind}@{window_range}): {query.expr}",
                condition="when setting loki.url is set (evaluated at window end)",
            )
        )
    if previous_window_available:
        planned.append(
            PlannedRequest(
                method="loki",
                target=f"self_improvement.previous_grades ({GradeWindow.D7}): grade queries at previous window end",
                condition="when previous data.json does not hold grades and setting loki.url is set",
            )
        )
    planned.extend(
        [
            PlannedRequest(
                method="loki",
                target=f"self_improvement.result_lines: {LINE_PREFIX} paged query_range [{window_range}]",
                condition="when setting loki.url is set",
                repeat="once per linked job with a compare",
            ),
            PlannedRequest(
                method="loki",
                target=f"self_improvement.usage_errors: {USAGE_ERRORS_LOGQL}",
                condition="when setting loki.url is set",
            ),
            PlannedRequest(
                method="prometheus",
                target="self_improvement.usage_group_commands: sum by (command) (increase(devops_cli_command_total[1h]))",
                condition="when setting prometheus.url is set",
                repeat="once per usage command group and linked item",
            ),
            PlannedRequest(
                method="prometheus",
                target="self_improvement.config_changes: "
                + _CONFIGMAP_CHANGES_QUERY.replace("{range}", window_range).replace(
                    "{namespaces}", namespaces_text
                ),
                condition="when setting prometheus.url is set and the review has namespaces",
            ),
            PlannedRequest(
                method="prometheus",
                target=f"self_improvement.retention_probe_prom: {_PROM_LOWEST_TS_QUERY}",
                condition="when setting prometheus.url is set",
            ),
            PlannedRequest(
                method="loki",
                target=f"self_improvement.retention_probe_loki: {_LOKI_RETENTION_PROBE_QUERY}",
                condition="when setting loki.url is set",
            ),
        ]
    )
    return planned


def _default_loki_metrics(
    queries: list[str], loki_url: str, at: str
) -> list[PrometheusQueryResult]:
    from devops_cli.k8s.logql import query_loki_metrics

    return list(query_loki_metrics(queries, loki_url, at=at))


def _default_prom_query(
    base_url: str, level: EgressLevel, expr: str, at: datetime
) -> PrometheusQueryResult:
    from devops_cli.prometheus.client import PrometheusClient

    with PrometheusClient(base_url, level) as client:
        return PrometheusQueryResult.from_instant_response(client.query(expr, at=utc_text(at)))


def _default_result_lines(
    loki_url: str, start: datetime, end: datetime, repo: RepoRef | None, job: str | None
) -> list[VersionAttempt]:
    return read_result_lines(loki_url, start=start, end=end, repo=repo, job=job)


def _scalar_value(result: PrometheusQueryResult) -> float | None:
    if not result.series:
        return None
    try:
        return float(result.series[0].value)
    except ValueError, IndexError:
        return None


def _collect_open_issue_decisions(
    snapshot: ListingSnapshot, loop_items: set[int]
) -> list[dict[str, JsonValue]]:
    decisions: list[dict[str, JsonValue]] = []
    for issue in snapshot.issues:
        if issue.pull_request and issue.state == "open":
            closed_refs = set(extract_closing_items(issue.body, repo=snapshot.repo))
            if closed_refs & loop_items:
                num = sorted(closed_refs & loop_items)[0]
                decisions.append(
                    {
                        "kind": "open_pr",
                        "ref": f"#{issue.number}",
                        "title": issue.title,
                        "detail": f"Closes loop item #{num}",
                    }
                )
        elif not issue.pull_request and issue.state == "open":
            if "owner/human" in {lbl.casefold() for lbl in issue.labels}:
                decisions.append(
                    {
                        "kind": "owner/human",
                        "ref": f"#{issue.number}",
                        "title": issue.title,
                        "detail": "Open owner/human item",
                    }
                )
    return decisions


def _collect_open_study_decisions(snapshot: ListingSnapshot) -> list[dict[str, JsonValue]]:
    open_issues = {
        issue.number
        for issue in snapshot.issues
        if not issue.pull_request and issue.state == "open"
    }
    return [
        {
            "kind": "devops-study",
            "ref": f"#{issue_num}",
            "title": study.topic,
            "detail": f"{study.date}: {study.decision}",
        }
        for issue_num, studies in study_lines(snapshot).items()
        if issue_num in open_issues
        for study in studies
    ]


def _collect_owner_decisions(
    snapshot: ListingSnapshot,
    *,
    effect_rows: Sequence[EffectRow],
    usage_ranked: Sequence[Mapping[str, JsonValue]],
    tier_candidates: Sequence[Mapping[str, JsonValue]],
) -> list[dict[str, JsonValue]]:
    decisions = _collect_open_issue_decisions(snapshot, {row.item for row in effect_rows})
    decisions.extend(_collect_open_study_decisions(snapshot))
    for row in effect_rows:
        if row.verdict in {"worse", "associated worse", "check the measure"}:
            decisions.append(
                {
                    "kind": row.verdict,
                    "ref": f"#{row.item}",
                    "title": row.label,
                    "detail": f"verdict={row.verdict}",
                }
            )
    for urow in usage_ranked:
        if urow.get("proposal_class") == "alias_candidate":
            decisions.append(
                {
                    "kind": "alias_candidate",
                    "ref": str(urow.get("command_path", "")),
                    "title": str(urow.get("name", "") or "alias"),
                    "detail": f"count={urow.get('count', 0)}",
                }
            )
    for trow in tier_candidates:
        if trow.get("held_by_owner"):
            decisions.append(
                {
                    "kind": "frontier_candidate",
                    "ref": str(trow.get("job", "")),
                    "title": str(trow.get("model", "")),
                    "detail": str(trow.get("reason", "")),
                }
            )
    return decisions


def _collect_candidates(
    *,
    failure_modes: Sequence[Mapping[str, JsonValue]],
    usage_ranked: Sequence[Mapping[str, JsonValue]],
    effect_rows: Sequence[EffectRow],
    linked_classes: frozenset[str],
    linked_paths: frozenset[str],
) -> list[dict[str, JsonValue]]:
    candidates: list[dict[str, JsonValue]] = []
    for fmode in failure_modes:
        count = fmode.get("count", 0)
        name = str(fmode.get("failure_class", ""))
        if (
            isinstance(count, (int, float))
            and count >= _FAILURE_CANDIDATE_MIN
            and name
            and name not in linked_classes
        ):
            candidates.append({"kind": "failure_class", "name": name, "count": count})
    for urow in usage_ranked:
        if urow.get("is_proposal") and str(urow.get("command_path", "")) not in linked_paths:
            candidates.append(
                {
                    "kind": "usage_error",
                    "name": f"{urow.get('command_path', '')} {urow.get('name', '')}".strip(),
                    "count": urow.get("count", 0),
                }
            )
    for erow in effect_rows:
        if erow.verdict in {"worse", "associated worse"}:
            candidates.append(
                {
                    "kind": "effect_regression",
                    "name": f"#{erow.item} {erow.label}",
                    "count": erow.after_n,
                }
            )
    return candidates


def _expired_self_improvement(
    link_coll: SignalLinksCollection,
    stored_by_key: Mapping[tuple[int, str, str], EffectRow],
    stored_before_bins: Mapping[str, list[dict[str, JsonValue]]],
    config_limits: list[dict[str, JsonValue]],
    retention_days: int,
) -> SelfImprovementReview:
    expired_effects: list[EffectRow] = []
    for item_signals in link_coll.items:
        for link in item_signals.links:
            label = (
                f"{link.path or ''} {link.name or ''} {link.error_kind or ''}".strip()
                or link.job
                or link.setting
                or link.kind
            )
            key = (item_signals.issue_number, link.kind, label)
            if key in stored_by_key:
                expired_effects.append(stored_by_key[key].model_copy(update={"stored": True}))
            else:
                expired_effects.append(
                    EffectRow(
                        item=item_signals.issue_number,
                        kind=link.kind,
                        series_key=f"{link.kind}:{link.job or link.path or link.setting or 'series'}",
                        role=link.role or "fix",
                        label=label,
                        verdict="expired",
                        reason=f"window started before {retention_days}d retention",
                    )
                )
    return SelfImprovementReview(
        expired=True,
        expired_reason=f"Source retention is {retention_days}d; live metrics skipped.",
        signal_links=[{"issue": it.issue_number, "count": len(it.links)} for it in link_coll.items],
        invalid_signal_lines=[row.model_dump() for row in link_coll.invalid_rows],
        loop_coverage=link_coll.coverage,
        effects=[row.model_dump(mode="json") for row in expired_effects],
        config_limits=config_limits,
        before_bins_by_item=dict(stored_before_bins),
    )


def _probe_error(probe: str, error: BaseException) -> dict[str, JsonValue]:
    """One error entry of a failed probe read, with the first line of its reason (#10908)."""
    text = str(error).strip()
    return {
        "status": "error",
        "probe": probe,
        "message": text.splitlines()[0] if text else type(error).__name__,
    }


def _probe_retention_and_config(
    settings: Settings,
    window: ReviewWindow,
    seconds_str: str,
    active_reads: Reads,
    query_prom: PrometheusQueryFn,
    query_loki: LokiMetricsFn,
    namespaces: ProjectNamespaces,
) -> ProbeResult:
    """Read the retention and ConfigMap probes. A failed read gives `None` as its measurement and
    an error entry with the probe name and the reason (#10908)."""
    prom_lowest_ts: datetime | None = None
    loki_probe_ok: float | None = None
    configmap_changes: int | None = 0
    errors: list[dict[str, JsonValue]] = []
    egress = configured_level(settings.ai)
    if settings.prometheus.url:
        try:
            active_reads.add(ReaderKind.PROMETHEUS)
            res_low = query_prom(settings.prometheus.url, egress, _PROM_LOWEST_TS_QUERY, window.end)
            raw_ts = _scalar_value(res_low)
            if raw_ts is not None:
                prom_lowest_ts = datetime.fromtimestamp(raw_ts, tz=UTC)
        except DevOpsCLIError as error:
            errors.append(_probe_error("prometheus", error))
    # With no namespace the review sends no ConfigMap read: the review sends no query with no
    # namespace (#10853).
    if settings.prometheus.url and namespaces.names:
        try:
            active_reads.add(ReaderKind.PROMETHEUS)
            cfg_q = _CONFIGMAP_CHANGES_QUERY.replace("{range}", seconds_str).replace(
                "{namespaces}", namespaces_value(namespaces.names)
            )
            res_cfg = query_prom(settings.prometheus.url, egress, cfg_q, window.end)
            cfg_val = _scalar_value(res_cfg)
            if cfg_val is not None:
                configmap_changes = round(cfg_val)
        except DevOpsCLIError as error:
            configmap_changes = None
            errors.append(_probe_error("configmap", error))
    if settings.loki.url:
        try:
            active_reads.add(ReaderKind.LOKI)
            [probe_res] = query_loki(
                [_LOKI_RETENTION_PROBE_QUERY], settings.loki.url, utc_text(window.start)
            )
            loki_probe_ok = _scalar_value(probe_res)
        except DevOpsCLIError as error:
            errors.append(_probe_error("loki", error))
    return ProbeResult(
        prom_lowest_ts=prom_lowest_ts,
        configmap_changes=configmap_changes,
        loki_probe_ok=loki_probe_ok,
        errors=errors,
    )


def _collect_grade_rows(
    loki_url: str | None,
    repo_ref: RepoRef,
    repo: str,
    window: ReviewWindow,
    seconds_str: str,
    active_reads: Reads,
    query_loki: LokiMetricsFn,
) -> tuple[list[dict[str, JsonValue]], list[dict[str, JsonValue]], list[dict[str, JsonValue]]]:
    grade_rows: list[dict[str, JsonValue]] = []
    efficiency_rows: list[dict[str, JsonValue]] = []
    failure_modes: list[dict[str, JsonValue]] = []
    if not loki_url:
        return grade_rows, efficiency_rows, failure_modes
    queries = plan_grade_queries(
        GradeWindow.D7, repo_ref, by_model=True, by_effort=True, window_range=seconds_str
    )
    answers: dict[str, PrometheusQueryResult] = {}
    try:
        exprs = [q.expr for q in queries]
        active_reads.add(ReaderKind.LOKI, len(exprs))
        results = query_loki(exprs, loki_url, utc_text(window.end))
        for q, ans in zip(queries, results, strict=True):
            answers[f"{q.kind}@{q.window}"] = ans
        report = build_grade_report(
            GradeWindow.D7, repo_ref, loki_url, answers, by_model=True, by_effort=True
        )
        for wf in report.workflows:
            cur = wf.measure
            grade_rows.append(
                {
                    "job": wf.job,
                    "repo": wf.repo or repo,
                    "grade": int(cur.grade.value) if cur.grade.value.isdigit() else None,
                    "grade_label": cur.grade.value,
                    "attempts": cur.attempts,
                    "successes": cur.successes,
                    "ratio": cur.ratio,
                    "ci_low": cur.lower,
                    "ci_high": cur.upper,
                    "verdict": cur.grade.value,
                    "infra_share": wf.infra_share,
                }
            )
            if cur.grade is not JobGrade.TOO_FEW and (
                not cur.grade.value.isdigit() or int(cur.grade.value) >= _EFFICIENCY_MIN_GRADE
            ):
                efficiency_rows.append(
                    {
                        "job": wf.job,
                        "tokens_per_success": (
                            wf.efficiency.tokens_per_success if wf.efficiency is not None else None
                        ),
                        "seconds_per_success": (
                            getattr(wf.efficiency, "seconds_per_success", None)
                            if wf.efficiency is not None
                            else None
                        ),
                    }
                )
            for fc in wf.top_classes:
                failure_modes.append(
                    {"job": wf.job, "failure_class": fc.failure_class, "count": fc.attempts}
                )
    except DevOpsCLIError:
        pass
    return grade_rows, efficiency_rows, failure_modes


def _collect_job_coverage(
    loki_url: str | None,
    linked_jobs: set[str],
    earliest_span: datetime,
    window: ReviewWindow,
    repo_ref: RepoRef,
    active_reads: Reads,
    fetch_lines: ResultLinesFn,
) -> tuple[dict[str, list[VersionAttempt]], list[dict[str, JsonValue]]]:
    attempts_by_job: dict[str, list[VersionAttempt]] = {}
    coverage_rows: list[dict[str, JsonValue]] = []
    if not (loki_url and linked_jobs):
        return attempts_by_job, coverage_rows
    expected_hours = round((window.end - window.start).total_seconds() / 3600.0, 1)
    for job_name in sorted(linked_jobs):
        try:
            active_reads.add(ReaderKind.LOKI)
            job_attempts = fetch_lines(loki_url, earliest_span, window.end, repo_ref, job_name)
            attempts_by_job[job_name] = job_attempts
            win_attempts = [a for a in job_attempts if window.start <= a.at <= window.end]
            oldest = min((a.at for a in job_attempts), default=None)
            covered_hours = (
                round(
                    (
                        max(a.at for a in win_attempts) - min(a.at for a in win_attempts)
                    ).total_seconds()
                    / 3600.0,
                    1,
                )
                if win_attempts
                else 0.0
            )
            coverage_rows.append(
                {
                    "job": job_name,
                    "oldest_line": oldest.isoformat() if oldest else None,
                    "covered_hours": covered_hours,
                    "expected_hours": expected_hours,
                    "partial": covered_hours < expected_hours,
                }
            )
        except DevOpsCLIError:
            attempts_by_job[job_name] = []
    return attempts_by_job, coverage_rows


def _evaluate_link_row(
    *,
    issue_number: int,
    link: Any,
    range_plan: ItemRangePlan,
    attempts_by_job: Mapping[str, Sequence[VersionAttempt]],
    usage_records: Sequence[UsageErrorRecord],
) -> EffectRow:
    if link.kind == "job_grade" and link.job:
        return evaluate_job_grade_compare(
            attempts_by_job.get(link.job, ()), item=issue_number, link=link, range_plan=range_plan
        )
    if link.kind == "job_efficiency" and link.job:
        return evaluate_job_efficiency_compare(
            attempts_by_job.get(link.job, ()), item=issue_number, link=link, range_plan=range_plan
        )
    if link.kind == "usage_error":
        a_bins = max(len(range_plan.after_bin_bounds), 1)
        b_bins = max(len(range_plan.before_bin_bounds), 1)
        if link.name or link.error_kind:
            return evaluate_usage_key_check(
                usage_records,
                item=issue_number,
                link=link,
                range_plan=range_plan,
                after_group_commands=[1000] * a_bins,
            )
        return evaluate_usage_rate_compare(
            usage_records,
            item=issue_number,
            link=link,
            range_plan=range_plan,
            before_group_commands=[1000] * b_bins,
            after_group_commands=[1000] * a_bins,
        )
    if link.kind == "tool_error":
        return evaluate_tool_error_compare(
            item=issue_number,
            link=link,
            range_plan=range_plan,
            before_errors=(),
            before_calls=(),
            after_errors=(),
            after_calls=(),
        )
    return EffectRow(
        item=issue_number,
        kind=link.kind,
        series_key=range_plan.series_key,
        role=link.role or "fix",
        label=link.setting or link.kind,
        verdict=range_plan.status_override or "not shown",
        reason=range_plan.reason,
        flags=range_plan.flags,
    )


def _extract_stored_state(
    earlier: ReviewData | None,
) -> tuple[
    dict[tuple[int, str, str], EffectRow],
    dict[str, list[dict[str, JsonValue]]],
    list[dict[str, JsonValue]],
]:
    stored_by_key: dict[tuple[int, str, str], EffectRow] = {}
    stored_before_bins: dict[str, list[dict[str, JsonValue]]] = {}
    prev_grades: list[dict[str, JsonValue]] = []
    if earlier is None or earlier.self_improvement is None:
        return stored_by_key, stored_before_bins, prev_grades
    for raw_row in earlier.self_improvement.effects:
        parsed_row = EffectRow.model_validate(raw_row)
        if parsed_row.p_value is not None or parsed_row.verdict in {"removed", "check the measure"}:
            stored_by_key[(parsed_row.item, parsed_row.kind, parsed_row.label)] = parsed_row
    stored_before_bins = dict(earlier.self_improvement.before_bins_by_item)
    prev_grades = list(earlier.self_improvement.grades)
    return stored_by_key, stored_before_bins, prev_grades


def _evaluate_all_effect_rows(
    *,
    link_coll: SignalLinksCollection,
    releases: Mapping[int, ItemReleaseInfo],
    stored_by_key: Mapping[tuple[int, str, str], EffectRow],
    all_linked_items: set[int],
    window: ReviewWindow,
    at: datetime,
    commits: Sequence[ClosingCommitRecord],
    prom_lowest_ts: datetime | None,
    loki_probe_ok: float | None,
    configmap_changes: int | None,
    attempts_by_job: Mapping[str, Sequence[VersionAttempt]],
    usage_records: Sequence[UsageErrorRecord],
) -> list[EffectRow]:
    raw_effects: list[EffectRow] = []
    same_series_map: dict[str, list[ItemReleaseInfo]] = defaultdict(list)
    for rel_item, rel_info in releases.items():
        if rel_item in all_linked_items:
            sig_obj = next(it for it in link_coll.items if it.issue_number == rel_item)
            for link in sig_obj.links:
                same_series_map[
                    f"{link.kind}:{link.job or link.path or link.setting or 'series'}"
                ].append(rel_info)
    for sig_item in link_coll.items:
        item_rel: ItemReleaseInfo | None = releases.get(sig_item.issue_number)
        merged_at = (
            item_rel.merged_at if item_rel is not None else (sig_item.closed_at or window.end)
        )
        for link in sig_item.links:
            skey = f"{link.kind}:{link.job or link.path or link.setting or 'series'}"
            label = (
                f"{link.path or ''} {link.name or ''} {link.error_kind or ''}".strip()
                or (
                    f"{link.job} ({link.measure or link.signal_class or 'success'})"
                    if link.job
                    else ""
                )
                or (link.setting or link.kind)
            )
            if (sig_item.issue_number, link.kind, label) in stored_by_key:
                raw_effects.append(stored_by_key[(sig_item.issue_number, link.kind, label)])
                continue
            range_plan = compute_item_range(
                item=sig_item.issue_number,
                series_key=skey,
                release=item_rel,
                merged_at=merged_at,
                now=at,
                same_series_releases=same_series_map.get(skey, ()),
                linked_items=frozenset(all_linked_items),
                series_code_globs=("src/devops_cli/roadmap/**/*.py",),
                commits=commits,
                retention_start=prom_lowest_ts,
                probe_before=loki_probe_ok,
                config_changes=configmap_changes,
            )
            raw_effects.append(
                _evaluate_link_row(
                    issue_number=sig_item.issue_number,
                    link=link,
                    range_plan=range_plan,
                    attempts_by_job=attempts_by_job,
                    usage_records=usage_records,
                )
            )
    return finalize_effect_rows(raw_effects, stored_by_key=stored_by_key, window_id=window.id)


def evaluate_self_improvement(
    checkout: Path,
    repo: str,
    window: ReviewWindow,
    settings: Settings,
    *,
    snapshot: ListingSnapshot | None = None,
    commits: Sequence[ClosingCommitRecord] = (),
    tags: Sequence[Tag] = (),
    reads: Reads | None = None,
    previous_data: ReviewData | None = None,
    store_getter: StoreObjectGetter | None = None,
    loki_metrics_fn: LokiMetricsFn | None = None,
    prometheus_fn: PrometheusQueryFn | None = None,
    result_lines_fn: ResultLinesFn | None = None,
    usage_records_fn: UsageRecordsFn | None = None,
    live_config: Mapping[str, Any] | None = None,
    now: datetime | None = None,
    retention_days: int = _RETENTION_DAYS,
    namespaces: ProjectNamespaces = _NO_NAMESPACE,
) -> SelfImprovementReview:
    """Collect the full `self_improvement` payload for `ReviewData` (#5219). The ConfigMap
    changes read only the `namespaces` of the review; with no namespace there is no read."""
    at = now or datetime.now(UTC)
    active_reads = reads if reads is not None else Reads()
    config_limits = collect_config_limits(settings, live_config=live_config)

    earlier = previous_data or load_earlier_review_data(
        repo, window.previous_id, store_getter=store_getter, settings=settings
    )
    stored_by_key, stored_before_bins, previous_grade_rows = _extract_stored_state(earlier)

    retention_cutoff = at - timedelta(days=retention_days) - _RETENTION_GRACE
    is_expired = window.start < retention_cutoff
    link_coll = (
        collect_signal_links(
            snapshot,
            window_start=window.start,
            window_end=window.end,
            retention_start=retention_cutoff if not is_expired else None,
        )
        if snapshot is not None
        else SignalLinksCollection()
    )
    all_linked_items = {item.issue_number for item in link_coll.items}
    releases = (
        resolve_item_release(checkout, commits, all_linked_items, tags=tags)
        if all_linked_items and commits
        else {}
    )
    if is_expired:
        return _expired_self_improvement(
            link_coll, stored_by_key, stored_before_bins, config_limits, retention_days
        )

    query_loki = loki_metrics_fn or _default_loki_metrics
    query_prom = prometheus_fn or _default_prom_query
    fetch_lines = result_lines_fn or _default_result_lines
    seconds_str = f"{max(int((window.end - window.start).total_seconds()), 1)}s"
    repo_ref = RepoRef(repo)
    earliest_span = window.start - timedelta(days=7)

    probe = _probe_retention_and_config(
        settings, window, seconds_str, active_reads, query_prom, query_loki, namespaces
    )
    grade_rows, efficiency_rows, failure_modes = _collect_grade_rows(
        settings.loki.url, repo_ref, repo, window, seconds_str, active_reads, query_loki
    )
    linked_jobs = {
        lnk.job
        for item_sig in link_coll.items
        for lnk in item_sig.links
        if lnk.kind in {"job_grade", "job_efficiency"} and lnk.job
    }
    attempts_by_job, coverage_rows = _collect_job_coverage(
        settings.loki.url, linked_jobs, earliest_span, window, repo_ref, active_reads, fetch_lines
    )

    usage_records: list[UsageErrorRecord] = []
    if usage_records_fn is not None and settings.loki.url:
        active_reads.add(ReaderKind.LOKI)
        usage_records = usage_records_fn(settings.loki.url, earliest_span, window.end)
    usage_rate_series: list[dict[str, JsonValue]] = []
    if usage_records:
        daily_counts = Counter(
            rec.at.strftime("%Y-%m-%d")
            for rec in usage_records
            if window.start <= rec.at <= window.end
        )
        usage_rate_series = [
            {
                "time": f"{day}T00:00:00Z",
                "label": "usage_errors_per_1k",
                "value": float(cnt),
                "entity": "prometheus",
            }
            for day, cnt in sorted(daily_counts.items())
        ]
    elif settings.loki.url and usage_records_fn is None:
        try:
            active_reads.add(ReaderKind.LOKI)
            _ = build_usage_error_report(
                since=window.start,
                until=window.end,
                source=UsageSource.LOKI,
                loki_url=settings.loki.url,
            )
        except DevOpsCLIError:
            pass

    final_effects = _evaluate_all_effect_rows(
        link_coll=link_coll,
        releases=releases,
        stored_by_key=stored_by_key,
        all_linked_items=all_linked_items,
        window=window,
        at=at,
        commits=commits,
        prom_lowest_ts=probe.prom_lowest_ts,
        loki_probe_ok=probe.loki_probe_ok,
        configmap_changes=probe.configmap_changes,
        attempts_by_job=attempts_by_job,
        usage_records=usage_records,
    )
    config_change_rows: list[dict[str, JsonValue]] = list(
        commits_matching_globs(
            commits,
            ["k8s/devops/configmap.example.yaml", "k8s/**/values*.yaml", "docs/adr/*.md"],
            start=window.start,
            end=window.end,
        )
    )
    if probe.configmap_changes is not None and probe.configmap_changes > 0:
        config_change_rows.append(
            {
                "sha": "live-configmap",
                "merged_at": window.end.isoformat(),
                "changes": probe.configmap_changes,
            }
        )
    owner_decisions = (
        _collect_owner_decisions(
            snapshot, effect_rows=final_effects, usage_ranked=(), tier_candidates=()
        )
        if snapshot is not None
        else []
    )
    candidates = _collect_candidates(
        failure_modes=failure_modes,
        usage_ranked=(),
        effect_rows=final_effects,
        linked_classes=frozenset(
            lnk.signal_class for it in link_coll.items for lnk in it.links if lnk.signal_class
        ),
        linked_paths=frozenset(lnk.path for it in link_coll.items for lnk in it.links if lnk.path),
    )

    return SelfImprovementReview(
        expired=False,
        grades=grade_rows,
        previous_grades=previous_grade_rows,
        failure_modes=failure_modes,
        signal_links=[{"issue": it.issue_number, "count": len(it.links)} for it in link_coll.items],
        invalid_signal_lines=[row.model_dump(mode="json") for row in link_coll.invalid_rows],
        loop_coverage=link_coll.coverage,
        effects=[row.model_dump(mode="json") for row in final_effects],
        usage_rate_series=usage_rate_series,
        usage_ranked=[],
        efficiency_rows=efficiency_rows,
        config_changes=config_change_rows,
        owner_decisions=owner_decisions,
        config_limits=config_limits,
        coverage_rows=coverage_rows,
        candidates=candidates,
        before_bins_by_item=stored_before_bins,
        probe_errors=probe.errors,
    )


__all__ = [
    "CHANGES_PATH_GLOBS",
    "collect_config_limits",
    "evaluate_self_improvement",
    "planned_self_improvement",
]
