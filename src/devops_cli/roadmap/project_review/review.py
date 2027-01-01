"""One project review run: the window, its facts, and where `data.json` goes (#4686, #4692).

The run reads the git facts from the checkout, then each fact of the catalog through its reader.
Its dry run starts no program and sends no request: it lists the git commands of the run, the
shared reads and each fact of the catalog, with a placeholder for each value that a read gives.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final

from devops_cli.config.settings import Settings, get_ai_api_key, load_settings
from devops_cli.core.repo import resolve_data_path
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions import ConfigurationError
from devops_cli.git.operations import git_argv
from devops_cli.github.repo_ref import RepoRef
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.project_profile import review_tag_pattern
from devops_cli.roadmap.project_review.catalog import (
    Catalog,
    load_catalog,
    namespace_labels_query,
    namespaces_value,
    utc_text,
)
from devops_cli.roadmap.project_review.cicd import collect_ci_cd
from devops_cli.roadmap.project_review.data import (
    CiCdReview,
    Collection,
    Fact,
    FactStatus,
    RepoReadiness,
    ReviewData,
    SreReview,
)
from devops_cli.roadmap.project_review.dispatch import ReadContext, plan_catalog, read_catalog
from devops_cli.roadmap.project_review.facts import collect_git_facts, complexity_fact
from devops_cli.roadmap.project_review.functional import functional_change
from devops_cli.roadmap.project_review.git_read import (
    blob_args,
    commit_before_args,
    default_ref_args,
    diff_args,
    generated_args,
    log_args,
    tag_args,
    tag_commit_args,
)
from devops_cli.roadmap.project_review.history import collect_review_history
from devops_cli.roadmap.project_review.narrative import generate_review_narrative
from devops_cli.roadmap.project_review.presentation import NOT_KNOWN
from devops_cli.roadmap.project_review.readers import Reads
from devops_cli.roadmap.project_review.readiness import (
    collect_readiness,
    planned_readiness,
    readiness_targets,
)
from devops_cli.roadmap.project_review.self_improvement import (
    evaluate_self_improvement,
    planned_self_improvement,
)
from devops_cli.roadmap.project_review.sre import evaluate_sre
from devops_cli.roadmap.project_review.window import (
    PeriodRequest,
    VersionRequest,
    WindowRequest,
    read_tags,
    resolve_window,
)

_FOLDER: Final = "project-review"
# The longest value that the summary of a fact shows; data.json holds the whole value.
_SHOWN_VALUE: Final = 100


def _ai_narrative_configured(settings: Settings) -> bool:
    """Return True when an AI endpoint or cloud provider key is configured for project reviews."""
    task_cfg = settings.ai.for_task("project_review")
    if task_cfg.provider == "gateway":
        return bool(task_cfg.gateway_url)
    if task_cfg.provider == "ollama":
        return bool(task_cfg.api_base_url)
    return bool(task_cfg.api_base_url or get_ai_api_key(settings))


def run_review(
    checkout: Path,
    repo: str,
    request: WindowRequest,
    *,
    catalog: Catalog | None = None,
    now: datetime | None = None,
    ref: str | None = None,
) -> ReviewData:
    """The data of the window that `request` names: the git facts read from `checkout`, then the
    facts of `catalog`, the shipped catalog by default, read at `now`."""
    pattern = review_tag_pattern(checkout)
    tags = read_tags(checkout, pattern)
    window = resolve_window(checkout, request, tags, pattern)
    git_list, hot_rows, found_commits = collect_git_facts(checkout, window, tags, pattern)
    facts = [*git_list, complexity_fact(checkout, window, hot_rows)]
    settings = load_settings()
    moment = now or datetime.now(UTC)
    context = ReadContext(
        checkout=checkout,
        repo=repo,
        window=window,
        settings=settings,
        now=moment,
    )
    active_catalog = catalog or load_catalog()
    result = read_catalog(active_catalog, context)
    if not any(
        fact.id.startswith("openspec.") and fact.status is FactStatus.OK for fact in result.facts
    ):
        titles_fact = next(
            (fact for fact in result.facts if fact.id == "listing.merged_titles"), None
        )
        titles = (
            [str(item) for item in titles_fact.value]
            if titles_fact is not None
            and titles_fact.status is FactStatus.OK
            and isinstance(titles_fact.value, list)
            else []
        )
        facts = [*facts, functional_change(checkout, window, titles)]
    readiness: list[RepoReadiness] = (
        collect_readiness(settings, session=context.session(), now=moment, ref=ref).repositories
        if readiness_targets(settings)
        else []
    )
    sre_eval: SreReview | None = evaluate_sre(
        checkout=checkout,
        repo=repo,
        window=window,
        prometheus_url=settings.prometheus.url,
        loki_url=settings.loki.url,
        alertmanager_url=settings.roadmap.incident.alertmanager_url,
        namespaces=result.namespaces,
        triggers=settings.roadmap.project_review.incident_triggers,
        commits=found_commits,
        tags=tags,
        toil_minutes=settings.roadmap.project_review.toil_minutes,
        now=moment,
    )
    sre: SreReview | None = (
        sre_eval
        if sre_eval is not None
        and (
            sre_eval.slos
            or sre_eval.unmeasured_slos
            or sre_eval.stage_sli is not None
            or sre_eval.golden_signals
            or sre_eval.capacity
            or sre_eval.toil is not None
            or sre_eval.silences is not None
            or sre_eval.incident is not None
        )
        else None
    )
    has_self_improvement = any(sec.id == "self_improvement" for sec in active_catalog.sections)
    self_improvement = None
    if has_self_improvement:
        from devops_cli.roadmap.project_review.closing_commit import (
            parse_closing_log,
        )
        from devops_cli.roadmap.project_review.git_read import closing_log_args, try_git
        from devops_cli.roadmap.stores.listing_snapshot import (
            FileSnapshotStore,
            review_listing,
            snapshot_root,
        )

        # The snapshots that the dispatch of a review and intake keep, in the state directory
        # of the roadmap (#9976).
        loaded_snapshot = review_listing().load(repo) or FileSnapshotStore(snapshot_root()).load(
            repo
        )
        raw_closing = (
            try_git(checkout, closing_log_args(since=window.start - timedelta(days=30)))
            if loaded_snapshot is not None
            else None
        )
        closing_commits = parse_closing_log(raw_closing, repo=repo) if raw_closing else []
        self_improvement = evaluate_self_improvement(
            checkout,
            repo,
            window,
            settings,
            snapshot=loaded_snapshot,
            commits=closing_commits,
            tags=tags,
            now=moment,
            namespaces=result.namespaces,
        )
    all_facts = [*facts, *result.facts]
    ci_cd: CiCdReview | None = None
    collection = result.collection
    if any(fact.reader == "github_runs" for fact in active_catalog.facts):
        ci_reads = Reads()
        ci_cd = collect_ci_cd(context.session(), repo, window, ci_reads, now=moment)
        if ci_reads.counts:
            merged_reads = dict(result.collection.reads)
            for kind_key, count in ci_reads.counts.items():
                merged_reads[str(kind_key)] = merged_reads.get(str(kind_key), 0) + count
            collection = Collection(reads=merged_reads, seconds=result.collection.seconds)
    history = collect_review_history(
        repo,
        window,
        all_facts,
        sre,
        review_root=review_folder(repo, window.id).parent,
    )
    data = ReviewData(
        repo=repo,
        window=window,
        facts=all_facts,
        disagreements=result.disagreements,
        collection=collection,
        readiness=readiness,
        sre=sre,
        self_improvement=self_improvement,
        ci_cd=ci_cd,
        history=history,
    )
    if _ai_narrative_configured(settings):
        try:
            narrative = generate_review_narrative(data, settings=settings)
        except ConfigurationError:
            narrative = None
        if narrative is not None:
            return data.model_copy(update={"narrative": narrative})
    return data


def review_folder(repo: str, window_id: str) -> Path:
    """The folder of one review under the data directory: `project-review/<owner>/<name>/<id>`."""
    owner, _, name = repo.partition("/")
    root = resolve_data_path(load_settings().data.dir)
    return root / _FOLDER / owner / name / window_id


def _plan_values(request: WindowRequest, repo: str | None) -> dict[str, str]:
    """The placeholders of a dry run: the times of a period, else a named placeholder for each
    value that a read gives; the repository and the values of its labels when `repo` is given;
    and the namespaces of the setting, which a settings load reads from files only, else a named
    placeholder for the namespaces that the read of the repository labels gives (#10852)."""
    texts = MESSAGES.roadmap.review_placeholders
    values = {name: texts[name] for name in ("start", "end", "range", "base", "head")}
    values["repo"] = repo or texts["repo"]
    ref = RepoRef(repo) if repo else None
    values["owner_label"] = ref.owner_label if ref else texts["owner_label"]
    values["repo_label"] = ref.repo_label if ref else texts["repo_label"]
    values["namespaces"] = namespaces_value(load_settings().roadmap.project_review.namespaces)
    if isinstance(request, PeriodRequest):
        seconds = int((request.end - request.start).total_seconds())
        values |= {
            "start": utc_text(request.start),
            "end": utc_text(request.end),
            "range": f"{seconds}s",
        }
    return values


def planned_review(
    checkout: Path,
    request: WindowRequest,
    *,
    repo: str | None = None,
    catalog: Catalog | None = None,
    ref: str | None = None,
) -> list[PlannedRequest]:
    """The git commands that a run of `request` starts, in order, then the reads of `catalog`,
    the shipped catalog by default."""
    texts = MESSAGES.roadmap.review_placeholders
    base, head = texts["base"], texts["head"]
    match request:
        case VersionRequest():
            window = [tag_commit_args(request.base_tag), tag_commit_args(request.head_tag)]
        case PeriodRequest():
            ref_name = texts["ref"]
            window = [
                default_ref_args(),
                commit_before_args(ref_name, f"@{int(request.start.timestamp())}"),
                commit_before_args(ref_name, f"@{int(request.end.timestamp())}"),
            ]
    pattern = review_tag_pattern(checkout)
    each = MESSAGES.roadmap.review_plan_each_file
    steps = [
        (tag_args(pattern), ""),
        *((args, "") for args in window),
        (log_args(base, head), ""),
        (diff_args(base, head), ""),
        (generated_args(head), ""),
        (blob_args(base, texts["path"]), each),
        (blob_args(head, texts["path"]), each),
    ]
    git = [
        PlannedRequest(
            method="git", target=str(checkout), argv=tuple(git_argv(checkout, *args)), repeat=repeat
        )
        for args, repeat in steps
    ]
    plan_values = _plan_values(request, repo)
    labels = (
        []
        if load_settings().roadmap.project_review.namespaces
        else [
            PlannedRequest(
                method="prometheus",
                target=namespace_labels_query(repo),
                condition=MESSAGES.roadmap.review_plan_namespace_labels,
            )
        ]
    )
    reads = [*labels, *plan_catalog(catalog or load_catalog(), plan_values, checkout)]
    readiness = planned_readiness(load_settings(), ref=ref)
    si_plan = planned_self_improvement(
        plan_values["range"],
        load_settings(),
        plan_values["repo"],
        namespaces=plan_values["namespaces"],
    )
    return [*git, *reads, *readiness, *si_plan]


def render_readiness(report: RepoReadiness) -> list[str]:
    """Format one repository's readiness rows as compact human-readable lines."""
    heading = MESSAGES.roadmap.review_readiness_heading.format(repo=report.repo)
    rows: list[str] = [heading]
    for fact in report.facts:
        state = fact.value["state"] if isinstance(fact.value, dict) else fact.status.value
        rows.append(f"  {fact.id}: {state} ({fact.source})")
    return rows


def _shown(fact: Fact) -> str:
    """The value of a fact in one short line."""
    if fact.status is not FactStatus.OK:
        return f"{fact.status}: {fact.reason}"
    text = json.dumps(fact.value, separators=(",", ":"))
    shown = text if len(text) <= _SHOWN_VALUE else f"{text[: _SHOWN_VALUE - 3]}..."
    return f"{shown} {fact.unit}"


def _render_slo_lines(sre: SreReview) -> list[str]:
    """One line for each SLO with a reading, and one line of "Not known" for each SLO with no
    series (#12259)."""
    if not (sre.slos or sre.unmeasured_slos):
        return []
    lines = ["SLOs:"]
    for row in sre.slos:
        sli_text = f"{row.sli.value:.3f}" if row.sli is not None else "-"
        used_text = "-" if row.budget_reading is None else f"{row.budget_used.value:.1%}"
        lines.append(f"  {row.slo}: {row.status} (sli={sli_text}, budget_used={used_text})")
    for slo in sre.unmeasured_slos:
        lines.append(f"  {slo}: {NOT_KNOWN} (sli=-, budget_used=-)")
    return lines


def _render_sre(sre: SreReview | None) -> list[str]:
    if sre is None:
        return []
    lines = _render_slo_lines(sre)
    if sre.incident is not None:
        lines.append(f"Incident: {sre.incident.summary}")
        if sre.incident.timeline:
            lines.append("  Timeline:")
            for entry in sre.incident.timeline:
                lines.append(f"    {entry.time_utc} {entry.event}")
        if sre.incident.error_log_reason:
            lines.append(
                MESSAGES.roadmap.review_error_log_line.format(reason=sre.incident.error_log_reason)
            )
        if sre.incident.action_items:
            lines.append("  Action items:")
            for item in sre.incident.action_items:
                lines.append(f"    [{item.type}] {item.item} ({item.issue})")
    return lines


def render_review(data: ReviewData, written: Path) -> str:
    """The window, one line for each fact, readiness rows when present, and `data.json` path."""
    texts = MESSAGES.roadmap
    window = data.window
    readiness_lines = [line for entry in data.readiness for line in render_readiness(entry)]
    sre_lines = _render_sre(data.sre)
    lines = [
        texts.review_window_line.format(
            id=window.id,
            kind=window.kind,
            base=window.base_sha,
            head=window.head_sha,
            start=window.start.isoformat(),
            end=window.end.isoformat(),
        ),
        texts.review_previous_line.format(id=window.previous_id or texts.review_no_previous),
        *(f"  {fact.id}: {_shown(fact)}" for fact in data.facts),
        *readiness_lines,
        *sre_lines,
        *(
            texts.review_disagreement_line.format(
                id=pair.id,
                left=pair.left,
                left_value=pair.left_value,
                right=pair.right,
                right_value=pair.right_value,
                difference=pair.difference,
                tolerance=pair.tolerance,
            )
            for pair in data.disagreements
        ),
        texts.review_collection_line.format(
            reads=", ".join(f"{kind} {count}" for kind, count in data.collection.reads.items())
            or texts.review_no_reads,
            seconds=data.collection.seconds,
        ),
        texts.review_wrote.format(path=written),
    ]
    return "\n".join(lines)
