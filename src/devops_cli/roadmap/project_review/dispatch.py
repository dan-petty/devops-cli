"""The dispatcher of the project review catalog (#4692): one read for each distinct query, the
value and the status of each fact, the disagreements, and the plan of a dry run.

For each fact in the catalog order the dispatcher fills the placeholders of the window, checks
the `requires` conditions, the first time of the series and the retention, and reads the query
once: the facts on one answer
share the read. A jq program of the fact gives the value of a listing, GitHub or OpenSpec answer,
with `$start` and `$end` (Unix seconds) and `$repo`. A Prometheus or Loki answer gives one sample
(`scalar`) or a row of each sample (`rows`, the largest value first).

| Condition | Status | Request |
| :--- | :--- | :--- |
| A `requires` condition is false | `skipped`, the reason names it | none; a `path:` condition reads git |
| The window starts before `not_before`, the first time of the series of the fact | `skipped`, the reason names that time | none |
| The window start is older than the retention, less a grace of 1 hour | `expired`, the reason names the retention | none |
| The fact holds `{namespaces}`, and the read of the namespace labels failed | `error`, the reason gives the error of that read | none |
| The fact holds `{namespaces}`, and the review has no namespace | `skipped`, the reason tells why | none |
| An earlier read of the reader kind got no answer from the network | `error`, the reason of that read | none |
| The read raises a project error | `error`, the first line of the error | sent |
| A row of a `rows` fact holds a namespace label outside the namespaces of the review, or a workload label and no `namespace` | `error`, the reason names the fact and the label, never a label value | sent |
| A query gives no series, and the fact names no `base` metric or that metric has no series in the time scope of the query | `skipped`, with the `no_series_reason` of a fact with no base | sent |
| A query gives no series, and the `base` metric of the fact has a series in the time scope of the query | `ok`, no rows or 0 | sent, and the probe of the base |
| A program gives no value | `skipped` | sent |

A `path:<path>` condition holds when the base and the head commits of the window hold the path
(#6612), not the working tree: a window from before the commit that added the path has nothing
to read there. `git ls-tree` reads the base first and the head only when the base holds the path,
once for each path of a review. A git failure stops the review, as each other git read of the
review does.

The probe of the base has the time scope of the query (#6612): a query that holds `{range}`
reads the window, so its probe reads the window; each other query reads only the window end, so
its probe reads the end.

A missing value is never 0, and a fact that is not `ok` has a null value. A read that gets no
answer from the network (a `ServiceRequestError` with no HTTP status) ends the reads of its reader
kind, so an address that does not answer costs one read and its retries, not one for each fact.
Each other exception stops the run.

The namespaces of the review are resolved once, before the first fact (#10853): the setting
`roadmap.project_review.namespaces` when it lists names, else one read of the namespaces that
carry the labels of the repository. Each fact, the row check of each `rows` fact and the SRE
section of the review use that one result.

A review gives no name of a workload outside the namespaces of the review (#6615). The loader
reads the `by (...)` and `on (...)` clauses of a query. The dispatcher also reads the labels of
each series of a `rows` fact (#6632): each series must hold only namespaces of the review in its
`_NAMESPACE_LABELS`, or, when it holds no namespace label, keep only labels in `_SAFE_ROW_LABELS`
(and `__name__`). Any series with an unlisted non-namespaced label makes the fact `error` by
default.
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final

from pydantic import JsonValue

from devops_cli.config.settings import Settings
from devops_cli.dry_run.requests import PlannedRequest, both
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.exceptions.http import ServiceRequestError
from devops_cli.git.operations import git_argv
from devops_cli.lang import MESSAGES
from devops_cli.models.prometheus import PrometheusQueryResult
from devops_cli.prometheus.client import PrometheusContentTypeError
from devops_cli.roadmap.project_review.catalog import (
    Catalog,
    CatalogFact,
    ReaderKind,
    ReaderRules,
    Shape,
    namespace_labels_query,
    render_query,
    utc_text,
    window_placeholders,
)
from devops_cli.roadmap.project_review.data import (
    Collection,
    Disagreement,
    Fact,
    FactStatus,
    ProjectNamespaces,
    ReviewWindow,
)
from devops_cli.roadmap.project_review.git_read import holds_path, path_args
from devops_cli.roadmap.project_review.readers import (
    PagedSession,
    Reads,
    read_github,
    read_listing,
    read_loki,
    read_prometheus,
    read_runs,
)
from devops_cli.roadmap.stores.listing_snapshot import (
    FileSnapshotStore,
    SnapshotStore,
    changed_listing,
    review_listing,
    snapshot_root,
)

_SETTING: Final = "setting:"
_WINDOW: Final = "window:"
_PATH: Final = "path:"
# The readers that read one answer for every fact of their kind, whatever the query says.
_ONE_READ: Final = frozenset({ReaderKind.LISTING, ReaderKind.OPENSPEC})
# A time that the plan of a dry run replaces with the watermark or the start of the window.
_SHOWN_SINCE: Final = datetime(2000, 1, 1, tzinfo=UTC)
_SHOWN_SINCE_TEXT: Final = "2000-01-01T00:00:00Z"
# A read that fails with one of these marks its facts `error`, and the review reads the others.
_READ_ERRORS: Final = (DevOpsCLIError, PrometheusContentTypeError)
# Prometheus and Loki delete a block of samples only when the whole block is past the retention,
# and a `--last` window starts at the whole minute before the time now less its days. So a start
# up to this grace before the retention limit is still read.
_RETENTION_GRACE: Final = timedelta(hours=1)
# The reads that tell whether the base metric of a fact has a series in the time scope of its
# query: the window for a query that holds `{range}`, else the window end.
_WINDOW_PROBE: Final = "group(last_over_time({base}[{range}]))"
_END_PROBE: Final = "group({base})"
_RANGE: Final = "{range}"
_NAMESPACES: Final = "{namespaces}"
# The labels that hold a namespace: `namespace`, the namespace of a target that a scrape keeps as
# `exported_namespace`, and the destination of an Argo CD application. In a series of a `rows`
# fact, each of them holds a namespace of the review, else the fact gives `error`.
_NAMESPACE_LABELS: Final = ("namespace", "exported_namespace", "dest_namespace")
# Safe-label allowlist for `rows` facts that keep no `_NAMESPACE_LABELS` (#6632): taken from the
# labels that shipped `rows` facts keep plus Prometheus histogram `le` and summary `quantile`.
# A non-namespaced series with any label (other than `__name__`) outside this safe list fails the
# guard by default, so an unknown workload or application label never leaks across namespaces.
_SAFE_ROW_LABELS: Final = frozenset(
    {
        "alertname",
        "cap",
        "code_class",
        "gpu",
        "health_status",
        "le",
        "model",
        "modelName",
        "outcome",
        "quantile",
        "resource",
        "result",
        "row",
        "rule_group",
        "state",
        "sync_status",
    }
)


def _github_session() -> PagedSession:
    from devops_cli.github.session import get_github_session

    return get_github_session()


@dataclass(frozen=True)
class ReadContext:
    """What the readers of one review read: the checkout, the repository as `owner/name`, the
    window, the settings and the time now. `snapshots` keeps the listing of intake,
    `review_snapshots` keeps the review's own snapshot of the listing, and `session` gives the
    GitHub session."""

    checkout: Path
    repo: str
    window: ReviewWindow
    settings: Settings
    now: datetime
    snapshots: SnapshotStore | None = None
    review_snapshots: SnapshotStore | None = None
    session: Callable[[], PagedSession] = _github_session


@dataclass(frozen=True)
class CatalogResult:
    """The facts of the catalog, the pairs that disagree, the reads of the collection and the
    namespaces of the review, which the SRE section reads too."""

    facts: list[Fact]
    disagreements: list[Disagreement]
    collection: Collection
    namespaces: ProjectNamespaces


@dataclass
class _Answer:
    """One read: its answer, or the error that it raised."""

    value: Any = None
    error: str | None = None
    text: str | None = field(default=None, repr=False)

    def json_text(self) -> str:
        """The answer as JSON text, made once for every program that reads it."""
        if self.text is None:
            self.text = json.dumps(self.value)
        return self.text


def _setting(settings: Settings, dotted: str) -> Any:
    value: Any = settings
    for part in dotted.split("."):
        value = getattr(value, part, None)
    return value


def _missing_path(path: str, context: ReadContext, paths: dict[str, str | None]) -> str | None:
    """The reason when the base or the head commit of the window does not hold `path`, or None.
    `paths` keeps the reason of each path that the review read, so git reads each path once."""
    if path not in paths:
        window = context.window
        commits = (window.base_sha, window.head_sha)
        missing = next(
            (commit for commit in commits if not holds_path(context.checkout, commit, path)), None
        )
        paths[path] = (
            None
            if missing is None
            else MESSAGES.roadmap.review_no_path.format(path=path, commit=missing)
        )
    return paths[path]


def _unmet(
    requires: Sequence[str], context: ReadContext, paths: dict[str, str | None]
) -> str | None:
    """The reason of the first condition that does not hold, or None."""
    texts = MESSAGES.roadmap
    for condition in requires:
        if condition.startswith(_SETTING):
            name = condition.removeprefix(_SETTING)
            if not _setting(context.settings, name):
                return texts.review_unset_setting.format(setting=name)
        elif condition.startswith(_WINDOW):
            kind = condition.removeprefix(_WINDOW)
            if context.window.kind != kind:
                return texts.review_other_window.format(kind=context.window.kind, needed=kind)
        elif condition.startswith(_PATH):
            reason = _missing_path(condition.removeprefix(_PATH), context, paths)
            if reason is not None:
                return reason
    return None


def _too_early(fact: CatalogFact, context: ReadContext) -> str | None:
    """The reason when the window starts before the first time of the series of `fact`, or
    None."""
    if fact.not_before is None or context.window.start >= fact.not_before:
        return None
    return MESSAGES.roadmap.review_before_first_time.format(
        start=utc_text(context.window.start), not_before=utc_text(fact.not_before)
    )


def _expired(days: int | None, context: ReadContext) -> str | None:
    """The reason when the window starts before the retention of `days` days, or None."""
    if days is None:
        return None
    limit = context.now - timedelta(days=days)
    if context.window.start >= limit - _RETENTION_GRACE:
        return None
    return MESSAGES.roadmap.review_past_retention.format(
        days=days, start=context.window.start.isoformat(), limit=limit.isoformat()
    )


def _read(fact: CatalogFact, query: str, context: ReadContext, reads: Reads) -> Any:
    """The answer of the reader of `fact` to `query`."""
    window = context.window
    match fact.reader:
        case ReaderKind.LISTING:
            snapshots = context.snapshots or FileSnapshotStore(snapshot_root())
            return read_listing(
                context.session(),
                context.repo,
                snapshots,
                reads,
                start=window.start,
                review_snapshots=context.review_snapshots or review_listing(),
                now=context.now,
            )
        case ReaderKind.GITHUB:
            return read_github(
                context.session(), query, window.start, reads, newest_first=fact.newest_first
            )
        case ReaderKind.GITHUB_RUNS:
            return read_runs(context.session(), query, window.start, window.end, reads)
        case ReaderKind.PROMETHEUS:
            from devops_cli.http.egress import configured_level
            from devops_cli.http.urls import service_base_url

            base = service_base_url(str(context.settings.prometheus.url), "prometheus.url")
            level = configured_level(context.settings.ai)
            return read_prometheus(base, level, query, window.end, reads)
        case ReaderKind.LOKI:
            return read_loki(str(context.settings.loki.url), query, window.end, reads)
        case ReaderKind.OPENSPEC:
            from devops_cli.roadmap.project_review.openspec_read import read_openspec

            return read_openspec(context.checkout, window.base_sha, window.head_sha, reads)


def _number(text: str) -> float | None:
    value = float(text)
    return value if math.isfinite(value) else None


def _vector_value(
    fact: CatalogFact, result: PrometheusQueryResult
) -> tuple[JsonValue, int | None, str | None]:
    """The value, the sample size and the reason of a fact with no value, from a vector."""
    texts = MESSAGES.roadmap
    if not result.series:
        return None, None, fact.no_series_reason or texts.review_no_series
    if fact.shape is Shape.SCALAR:
        if len(result.series) > 1:
            return None, None, texts.review_many_series.format(count=len(result.series))
        value = _number(result.series[0].value)
        return (value, None, None) if value is not None else (None, None, texts.review_not_number)
    rows: list[dict[str, JsonValue]] = []
    for series in result.series:
        value = _number(series.value)
        if value is not None:
            labels = {key: text for key, text in series.labels.items() if key != "__name__"}
            rows.append({"labels": dict(labels), "value": value})
    rows.sort(key=lambda row: -float(str(row["value"])))
    return list(rows), len(rows), None


def _foreign_workload(result: PrometheusQueryResult, namespaces: Sequence[str]) -> str | None:
    """The first offending label of `result`, or None (#6615, #6632): first any label in
    `_NAMESPACE_LABELS` whose value is outside `namespaces`; otherwise, for a series with no label
    in `_NAMESPACE_LABELS`, the sorted first label (excluding `__name__`) not in `_SAFE_ROW_LABELS`.
    No label value ever leaves this function."""
    for series in result.series:
        labels = series.labels
        foreign = [
            key for key in _NAMESPACE_LABELS if key in labels and labels[key] not in namespaces
        ]
        if foreign:
            return foreign[0]
        if any(key in labels for key in _NAMESPACE_LABELS):
            continue
        unsafe = [key for key in labels if key != "__name__" and key not in _SAFE_ROW_LABELS]
        if unsafe:
            return min(unsafe)
    return None


def _program_value(
    fact: CatalogFact, answer: _Answer, arguments: Mapping[str, Any]
) -> tuple[JsonValue, int | None, str | None]:
    """The value and the sample size that the jq programs of `fact` give."""
    import jq

    def run(program: str) -> list[Any]:
        return list(jq.compile(program, args=dict(arguments)).input_text(answer.json_text()).all())

    found = run(fact.value or ".")
    if not found:
        return None, None, MESSAGES.roadmap.review_no_value
    value: JsonValue = found[0] if len(found) == 1 else found
    sizes = run(fact.n) if fact.n else []
    n = sizes[0] if len(sizes) == 1 and isinstance(sizes[0], int) else None
    return value, n, None


def _fact(
    fact: CatalogFact,
    query: str,
    *,
    status: FactStatus = FactStatus.OK,
    value: JsonValue = None,
    n: int | None = None,
    reason: str = "",
) -> Fact:
    return Fact(
        id=fact.id,
        section=fact.section,
        value=value if status is FactStatus.OK else None,
        unit=fact.unit,
        n=n if status is FactStatus.OK else None,
        source=fact.reader,
        query=query,
        definition=fact.definition,
        read_at=datetime.now(UTC),
        status=status,
        reason=reason,
    )


def _numeric(fact: Fact | None) -> float | None:
    if fact is None or fact.status is not FactStatus.OK:
        return None
    value = fact.value
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def disagreements(catalog: Catalog, facts: Sequence[Fact]) -> list[Disagreement]:
    """Each pair of the catalog whose two `ok` numbers differ by more than its tolerance."""
    by_id = {fact.id: fact for fact in facts}
    found: list[Disagreement] = []
    for pair in catalog.disagreements:
        left, right = _numeric(by_id.get(pair.left)), _numeric(by_id.get(pair.right))
        if left is None or right is None:
            continue
        largest = max(abs(left), abs(right))
        difference = abs(left - right) / largest if largest else 0.0
        if difference > pair.tolerance:
            found.append(
                Disagreement(
                    id=pair.id,
                    left=pair.left,
                    right=pair.right,
                    left_value=left,
                    right_value=right,
                    difference=round(difference, 4),
                    tolerance=pair.tolerance,
                    definition=pair.definition,
                )
            )
    return found


def _first_line(error: BaseException) -> str:
    text = str(error).strip()
    return text.splitlines()[0] if text else type(error).__name__


@dataclass
class _Answers:
    """The answer of each distinct read of one review, and the reason of each reader kind whose
    read got no answer from the network."""

    context: ReadContext
    reads: Reads
    held: dict[tuple[str, ...], _Answer] = field(default_factory=dict)
    down: dict[ReaderKind, str] = field(default_factory=dict)
    namespaces: tuple[str, ...] = ()

    def get(self, fact: CatalogFact, query: str) -> _Answer:
        """The answer of the reader of `fact` to `query`, read once for each distinct query."""
        key = (
            (fact.reader,)
            if fact.reader in _ONE_READ
            else (fact.reader, query, str(fact.newest_first))
        )
        if key not in self.held:
            self.held[key] = self._read(fact, query)
        return self.held[key]

    def _read(self, fact: CatalogFact, query: str) -> _Answer:
        if (reason := self.down.get(fact.reader)) is not None:
            return _Answer(error=reason)
        try:
            return _Answer(_read(fact, query, self.context, self.reads))
        except _READ_ERRORS as error:
            reason = _first_line(error)
            if isinstance(error, ServiceRequestError) and error.status_code is None:
                self.down[fact.reader] = reason
            return _Answer(error=reason)


def resolve_namespaces(context: ReadContext, reads: Reads) -> ProjectNamespaces:
    """The namespaces of the review: the setting `roadmap.project_review.namespaces` when it lists
    names, with no read; else the namespaces that carry the labels `roadmap.devops-cli/owner` and
    `roadmap.devops-cli/repo` of the repository (ADR 0022, #10659). A namespace with no such label
    is never read. No address of Prometheus or no labeled namespace gives a reason, and a failed
    read gives its error (#10854)."""
    texts = MESSAGES.roadmap
    configured = tuple(context.settings.roadmap.project_review.namespaces)
    if configured:
        return ProjectNamespaces(names=configured)
    if context.settings.prometheus.url is None:
        return ProjectNamespaces(reason=texts.review_unset_setting.format(setting="prometheus.url"))
    from devops_cli.http.egress import configured_level
    from devops_cli.http.urls import service_base_url

    base = service_base_url(str(context.settings.prometheus.url), "prometheus.url")
    try:
        result = read_prometheus(
            base,
            configured_level(context.settings.ai),
            namespace_labels_query(context.repo),
            context.window.end,
            reads,
        )
    except _READ_ERRORS as error:
        return ProjectNamespaces(
            error=texts.review_namespaces_unread.format(
                repo=context.repo, reason=_first_line(error)
            )
        )
    names = sorted({s.labels["namespace"] for s in result.series if "namespace" in s.labels})
    if not names:
        return ProjectNamespaces(reason=texts.review_no_namespace.format(repo=context.repo))
    return ProjectNamespaces(names=tuple(names))


def _reads_namespaces(fact: CatalogFact) -> bool:
    """Whether the query or the base of `fact` holds the placeholder `{namespaces}`."""
    return _NAMESPACES in f"{fact.query}{fact.base or ''}"


def _reads_window(fact: CatalogFact) -> bool:
    """Whether the query of `fact` reads the window: a range vector or a subquery of `{range}`.
    Each other query reads only the window end."""
    return _RANGE in fact.query


def _placeholders(fact: CatalogFact, values: Mapping[str, str]) -> Mapping[str, str]:
    """`values` for the queries of `fact`: the label of a metric holds the casefolded name of the
    repository (ADR 0022), and each other reader takes the spelling of the review. A plan can hold
    a named placeholder, which is not a repository."""
    if fact.reader is not ReaderKind.PROMETHEUS:
        return values
    return {**values, "repo": values["repo"].casefold()}


def _probe(fact: CatalogFact, values: Mapping[str, str]) -> str:
    """The read that tells whether the base metric of `fact` has a series in the time scope of
    its query: the window, or the window end."""
    base = render_query(str(fact.base), values)
    if _reads_window(fact):
        return _WINDOW_PROBE.format(base=base, range=values["range"])
    return _END_PROBE.format(base=base)


def _no_series(fact: CatalogFact, query: str, values: Mapping[str, str], answers: _Answers) -> Fact:
    """`fact` when its answer has no series: none, as no rows or 0, when its base metric has a
    series in the time scope of the query; else `skipped`, because a missing metric is never 0."""
    probe = answers.get(fact, _probe(fact, values))
    if probe.error is not None:
        return _fact(fact, query, status=FactStatus.ERROR, reason=probe.error)
    if not probe.value.series:
        base = render_query(str(fact.base), values)
        texts = MESSAGES.roadmap
        reason = (
            texts.review_no_base_series.format(base=base)
            if _reads_window(fact)
            else texts.review_no_base_series_at_end.format(base=base, end=values["end"])
        )
        return _fact(fact, query, status=FactStatus.SKIPPED, reason=reason)
    if fact.shape is Shape.ROWS:
        return _fact(fact, query, value=[], n=0)
    return _fact(fact, query, value=0.0)


def _read_fact(
    fact: CatalogFact,
    query: str,
    values: Mapping[str, str],
    arguments: Mapping[str, Any],
    answers: _Answers,
) -> Fact:
    """`fact` from the answer of its query."""
    answer = answers.get(fact, query)
    if answer.error is not None:
        return _fact(fact, query, status=FactStatus.ERROR, reason=answer.error)
    if fact.reader in (ReaderKind.PROMETHEUS, ReaderKind.LOKI):
        if not answer.value.series and fact.base is not None:
            return _no_series(fact, query, values, answers)
        if fact.shape is Shape.ROWS and (
            label := _foreign_workload(answer.value, answers.namespaces)
        ):
            reason = MESSAGES.roadmap.review_foreign_workload.format(id=fact.id, label=label)
            return _fact(fact, query, status=FactStatus.ERROR, reason=reason)
        value, n, empty = _vector_value(fact, answer.value)
    else:
        try:
            value, n, empty = _program_value(fact, answer, arguments)
        except ValueError as error:
            return _fact(fact, query, status=FactStatus.ERROR, reason=_first_line(error))
    if empty is not None:
        return _fact(fact, query, status=FactStatus.SKIPPED, reason=empty)
    return _fact(fact, query, value=value, n=n)


def read_catalog(catalog: Catalog, context: ReadContext) -> CatalogResult:
    """Each fact of `catalog` for the window of `context`, in the catalog order."""
    started = time.monotonic()
    reads = Reads()
    scope = resolve_namespaces(context, reads)
    values = window_placeholders(context.window, context.repo, scope.names)
    arguments = {
        "start": int(context.window.start.timestamp()),
        "end": int(context.window.end.timestamp()),
        "repo": context.repo,
    }
    answers = _Answers(context, reads, namespaces=scope.names)
    paths: dict[str, str | None] = {}
    facts: list[Fact] = []
    for fact in catalog.facts:
        rules = catalog.rules(fact)
        reason = _unmet(rules.requires, context, paths) or _too_early(fact, context)
        expired = None if reason else _expired(rules.retention_days, context)
        named = _placeholders(fact, values)
        query = render_query(fact.query, named)
        if reason is None and expired is None and _reads_namespaces(fact) and not scope.names:
            # A failed read of the labels is an error, not a missing label (#10854).
            status = FactStatus.SKIPPED if scope.error is None else FactStatus.ERROR
            facts.append(_fact(fact, query, status=status, reason=scope.missing(context.repo)))
        elif reason is not None:
            facts.append(_fact(fact, query, status=FactStatus.SKIPPED, reason=reason))
        elif expired is not None:
            facts.append(_fact(fact, query, status=FactStatus.EXPIRED, reason=expired))
        else:
            facts.append(_read_fact(fact, query, named, arguments, answers))
    collection = Collection(
        reads=dict(answers.reads.counts), seconds=round(time.monotonic() - started, 1)
    )
    return CatalogResult(facts, disagreements(catalog, facts), collection, scope)


def _condition(requires: Sequence[str]) -> str:
    texts = MESSAGES.roadmap
    shown = []
    for condition in requires:
        kind, _, name = condition.partition(":")
        shown.append(texts.review_plan_condition[kind].format(name=name))
    return " and ".join(shown)


def plan_catalog(
    catalog: Catalog, values: Mapping[str, str], checkout: Path
) -> list[PlannedRequest]:
    """The reads that a run of `catalog` sends, shared reads first, then each fact with its
    reader kind and its rendered query. A value that only a read gives is a named placeholder."""
    from devops_cli.roadmap.project_review.openspec_read import (
        ARCHIVE,
        archived_args,
        lines_args,
        requirement_args,
        show_args,
    )

    texts = MESSAGES.roadmap.review_placeholders
    kinds = {fact.reader for fact in catalog.facts}
    repo, base, head = values["repo"], values["base"], values["head"]
    shared: list[PlannedRequest] = []
    if ReaderKind.LISTING in kinds:
        shown = changed_listing(_SHOWN_SINCE)
        shared.extend(
            PlannedRequest(
                method="GET",
                target=f"repos/{repo}/issues?{shown.replace(_SHOWN_SINCE_TEXT, since)}",
                condition=condition,
            )
            for since, condition in (
                (texts["watermark"], MESSAGES.roadmap.review_plan_snapshot),
                (values["start"], MESSAGES.roadmap.review_plan_no_snapshot),
            )
        )
    checked = dict.fromkeys(
        condition.removeprefix(_PATH)
        for fact in catalog.facts
        for condition in catalog.rules(fact).requires
        if condition.startswith(_PATH)
    )
    for path in checked:
        shared.extend(
            PlannedRequest(
                "git",
                str(checkout),
                tuple(git_argv(checkout, *path_args(commit, path))),
                condition=condition,
            )
            for commit, condition in (
                (base, ""),
                (head, MESSAGES.roadmap.review_plan_base_holds.format(path=path)),
            )
        )
    if ReaderKind.OPENSPEC in kinds:
        when = _condition(catalog.readers.get(ReaderKind.OPENSPEC, ReaderRules()).requires)
        folder = f"{ARCHIVE}/{texts['change']}/"
        steps = [archived_args(base, head), lines_args(head, [folder])]
        totals = [requirement_args(base), requirement_args(head)]
        shared.extend(
            [
                *(
                    PlannedRequest(
                        "git", str(checkout), tuple(git_argv(checkout, *args)), condition=when
                    )
                    for args in steps
                ),
                PlannedRequest(
                    "openspec",
                    texts["change"],
                    ("openspec", *show_args(texts["change"])),
                    condition=when,
                    repeat=MESSAGES.roadmap.review_plan_each_change,
                ),
                *(
                    PlannedRequest(
                        "git", str(checkout), tuple(git_argv(checkout, *args)), condition=when
                    )
                    for args in totals
                ),
            ]
        )
    each: list[PlannedRequest] = []
    for fact in catalog.facts:
        named = _placeholders(fact, values)
        condition = _condition(catalog.rules(fact).requires)
        if fact.not_before is not None:
            first = MESSAGES.roadmap.review_plan_first_time.format(time=utc_text(fact.not_before))
            condition = both(condition, first)
        each.append(
            PlannedRequest(
                method=fact.reader,
                target=f"{fact.id}: {render_query(fact.query, named)}",
                condition=condition,
                repeat=(
                    MESSAGES.roadmap.review_plan_each_slice
                    if fact.reader is ReaderKind.GITHUB_RUNS
                    else ""
                ),
            )
        )
        if fact.base is not None:
            empty = MESSAGES.roadmap.review_plan_probe.format(fact=fact.id)
            each.append(
                PlannedRequest(
                    method=fact.reader,
                    target=f"{fact.id}: {_probe(fact, named)}",
                    condition=" and ".join(part for part in (condition, empty) if part),
                )
            )
    return [*shared, *each]


def _planned_fact_note(catalog: Catalog, settings: Settings, fact: CatalogFact) -> str:
    """Unset setting reason, condition text, or no-condition note for one catalog fact."""
    texts = MESSAGES.roadmap
    requires = catalog.rules(fact).requires
    for condition in requires:
        if condition.startswith(_SETTING):
            name = condition.removeprefix(_SETTING)
            if not _setting(settings, name):
                return texts.review_unset_setting.format(setting=name)
    return _condition(requires) if requires else texts.review_plan_no_condition


def planned_sections(catalog: Catalog, settings: Settings) -> str:
    """List each `service.repos` entry with catalog sections, fact IDs, and conditions."""
    texts = MESSAGES.roadmap
    if not settings.service.repos:
        return texts.review_plan_no_repos
    by_section: dict[str, list[CatalogFact]] = {}
    for fact in catalog.facts:
        by_section.setdefault(fact.section, []).append(fact)
    blocks: list[str] = []
    for repo in settings.service.repos:
        lines = [texts.review_plan_repo_heading.format(repo=repo)]
        for section in catalog.sections:
            lines.append(f"  {section.title}")
            for fact in by_section.get(section.id, ()):
                note = _planned_fact_note(catalog, settings, fact)
                lines.append(f"    {fact.id}: {note}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
