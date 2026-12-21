"""The fact catalog of the project review (#4692): `catalog.yaml`, its JSON Schema, and the
placeholders of a window.

The catalog names each fact that a reader other than git gives: its id, its reader kind, its
section, its query template, its unit and its definition, with optional `requires` conditions and
a retention. It also names the sections, the retention of each reader kind and the pairs of facts
that must agree. A new fact is data and needs no code.

`catalog.schema.json` (Draft 2020-12) is the one definition of the form, and `jsonschema`
validates each catalog against it before any read. JSON Schema cannot compare two values of one
document, so the loader also refuses two facts with one id, a section that `sections` does not
list and a disagreement that names an unknown fact. Each refusal raises `RoadmapReviewError` with
a message that names the fact, or its index when it has no id, and the field. The message does
not quote the refused value.

The schema refuses a query of a Service metric (`devops_cli_service_`) with no `{repo}`, and the
loader also refuses each selector of a Service metric, in `query` or `base`, whose own braces hold
no matcher `repo="{repo}"`: a ratio whose numerator has no such matcher adds the repositories
together.

A review gives no name of a workload outside the namespaces of the review (#6615). The loader
refuses a `rows` fact whose query names `namespace` or `pod` in a `by (...)` or `on (...)` clause
and holds no matcher `namespace=~"{namespaces}"` in the query and in its `base`: the probe of the
base tells whether an empty answer is "none", so a base of all namespaces makes an empty answer of
the project `ok`. A fixed namespace alone, such as `namespace="devops"`, is not the namespaces of
the review, and the row check of the dispatcher then gives `error` in each review of another
repository (#10853). A fixed namespace next to `{namespaces}` reads that namespace only in the
review that owns it. A negative matcher still reads every other namespace, so it does not scope
the fact. A `scalar` fact is one number with no label, so the rule does not apply to it. The rule
reads only the clauses; the dispatcher also checks the labels of each row that a `rows` fact
gives.

The base metric of a fact, the leading metric name of its `base` selector, is a metric of its
query (#6612): the loader refuses a fact whose query does not name the base metric as a whole
metric name, unless the fact gives `base_reason`, a text that says why its base is another metric.
A probe of another metric makes an empty answer `ok` for a window in which the queried metric did
not exist.

A fact can give `not_before`, the first time of its series, as UTC `YYYY-MM-DDTHH:MM:SSZ`: the
dispatcher skips the fact for a window that starts before it, for example a count of Jobs by a
name that a rename brought. A fact with no `base` can give `no_series_reason`, the reason of
`skipped` when its query matches no series, for example a gauge that no code emits yet.

The dispatcher replaces only the nine placeholders, with a regular expression: PromQL and LogQL
hold braces, so `str.format` cannot fill them. `{owner_label}` and `{repo_label}` are the values
of the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` that the Service puts on
the Jobs and pods of the repository (`RepoRef.owner_label` and `RepoRef.repo_label`). A runner
fact joins `kube_job_labels` or `kube_pod_labels` on them (#10855). `{namespaces}` is the
namespaces of the review joined with `|`, the value of a matcher `namespace=~"{namespaces}"`
(#6615). They are the setting `roadmap.project_review.namespaces` when it holds names, else the
namespaces that carry the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` of the
repository (ADR 0022, #10659), read once for each review (#10853).
"""

from __future__ import annotations

import dataclasses
import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Final

import yaml

from devops_cli.exceptions.roadmap import RoadmapReviewError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.project_review.data import ReviewWindow

CATALOG_FILE: Final[Path] = Path(__file__).with_name("catalog.yaml")
SCHEMA_FILE: Final[Path] = Path(__file__).with_name("catalog.schema.json")
PLACEHOLDERS: Final = (
    "start",
    "end",
    "range",
    "base",
    "head",
    "repo",
    "owner_label",
    "repo_label",
    "namespaces",
)
COLOR_ROLES: Final[tuple[str, ...]] = ("cat.1", "cat.2", "cat.3")
# The names that a jq program of a fact reads: the window times in Unix seconds and the repository.
PROGRAM_ARGUMENTS: Final = ("start", "end", "repo")
_PLACEHOLDER: Final = re.compile(r"\{(" + "|".join(PLACEHOLDERS) + r")\}")
_TIME: Final = "%Y-%m-%dT%H:%M:%SZ"
_FACTS: Final = "facts"
# A metric of the Service: its value is the value of one repository only with `repo="{repo}"`.
_SERVICE_METRIC: Final = re.compile(r"\bdevops_cli_service_[a-z_]+")
_REPO_MATCHER: Final = re.compile(r'(?:^|,)\s*repo\s*=\s*"\{repo\}"\s*(?:,|$)')
# The labels that name a workload, the label list of a `by (...)` or `on (...)` clause, and the
# matcher of the namespaces of the review: a fixed `namespace="..."` or `namespace!="..."` does not
# match (#10853).
_WORKLOAD_LABELS: Final = frozenset({"namespace", "pod"})
_GROUPING: Final = re.compile(r"\b(?:by|on)\s*\(([^)]*)\)")
_NAMESPACE_MATCHER: Final = re.compile(r'\bnamespace\s*=~\s*"\{namespaces\}"')
# The leading metric name of a selector, and the characters of a metric name.
_METRIC_NAME: Final = re.compile(r"[a-zA-Z_:][a-zA-Z0-9_:]*")
_NAME_CHAR: Final = "[a-zA-Z0-9_:]"


class ReaderKind(StrEnum):
    """A reader of the dispatcher, and the source that it reads."""

    LISTING = "listing"
    GITHUB = "github"
    GITHUB_RUNS = "github_runs"
    PROMETHEUS = "prometheus"
    LOKI = "loki"
    OPENSPEC = "openspec"


class Shape(StrEnum):
    """How an answer of Prometheus or Loki gives its value: one sample, or a row of each sample."""

    SCALAR = "scalar"
    ROWS = "rows"


@dataclass(frozen=True)
class Section:
    """A section of the review."""

    id: str
    title: str


@dataclass(frozen=True)
class ReaderRules:
    """The retention in days, optional source start `since`, and conditions of a reader or fact."""

    retention_days: int | None = None
    requires: tuple[str, ...] = ()
    since: datetime | None = None


@dataclass(frozen=True)
class CatalogFact:
    """One fact of the catalog. `value` and `n` are jq programs over the answer of the read.
    `base` is a selector of the metric that a `prometheus` fact reads: an answer with no series is
    none only when that metric has a series in the time scope of the query, the window for a query
    that holds `{range}`, else the window end. Its metric is a metric of the query, else
    `base_reason` says why the base is another metric. `not_before` is the first time of the series
    of the fact: a window that starts before it does not read the fact. `no_series_reason` is the
    reason of an answer with no series of a fact with no `base`."""

    id: str
    reader: ReaderKind
    section: str
    query: str
    unit: str
    definition: str
    value: str | None = None
    n: str | None = None
    shape: Shape | None = None
    requires: tuple[str, ...] = ()
    retention_days: int | None = None
    newest_first: str | None = None
    base: str | None = None
    base_reason: str | None = None
    not_before: datetime | None = None
    no_series_reason: str | None = None
    since: datetime | None = None


@dataclass(frozen=True)
class Agreement:
    """Two facts that must agree within `tolerance`, a relative difference."""

    id: str
    left: str
    right: str
    tolerance: float
    definition: str


@dataclass(frozen=True)
class Catalog:
    """The sections, the rules of each reader kind, the facts and the pairs that must agree."""

    sections: tuple[Section, ...]
    readers: Mapping[str, ReaderRules]
    facts: tuple[CatalogFact, ...]
    disagreements: tuple[Agreement, ...]
    colors: Mapping[str, str] = dataclasses.field(default_factory=dict)

    def rules(self, fact: CatalogFact) -> ReaderRules:
        """The retention, `since`, and conditions of `fact` over its reader defaults."""
        kind = self.readers.get(fact.reader, ReaderRules())
        retention = fact.retention_days if fact.retention_days is not None else kind.retention_days
        since = fact.since if fact.since is not None else kind.since
        return ReaderRules(retention, (*kind.requires, *fact.requires), since=since)


def _days(text: str | None) -> int | None:
    return None if text is None else int(text.removesuffix("d"))


def _first_time(
    source: Path, entry: Mapping[str, Any], field: str = "not_before"
) -> datetime | None:
    """The UTC time of `field` on `entry`, refusing impossible calendar dates."""
    text = entry.get(field)
    if text is None:
        return None
    try:
        return datetime.strptime(text, _TIME).replace(tzinfo=UTC)
    except ValueError as error:
        texts = MESSAGES.roadmap
        subject = texts.review_catalog_fact.format(id=entry["id"]) if "id" in entry else source.name
        reason = texts.review_catalog_bad_field.format(
            subject=subject,
            field=field,
            rule=texts.review_catalog_bad_time,
        )
        raise RoadmapReviewError(
            texts.review_catalog_refused.format(path=source, reason=reason)
        ) from error


def _subject(document: Any, path: Sequence[Any]) -> str:
    """The fact at `path` by its id, or by its index when it has no id; else the path itself."""
    if len(path) >= 2 and path[0] == _FACTS and isinstance(path[1], int):
        fact = document[_FACTS][path[1]]
        found = fact.get("id") if isinstance(fact, Mapping) else None
        if isinstance(found, str):
            return MESSAGES.roadmap.review_catalog_fact.format(id=found)
        return MESSAGES.roadmap.review_catalog_fact_index.format(index=path[1] + 1)
    return "/".join(str(part) for part in path) or MESSAGES.roadmap.review_catalog_root


def _schema_refusal(source: Path, document: Any, error: Any) -> RoadmapReviewError:
    """The refusal of the first schema error, with no quote of the refused value."""
    texts = MESSAGES.roadmap
    path = list(error.absolute_path)
    subject = _subject(document, path)
    if error.validator == "required":
        absent = [name for name in error.validator_value if name not in error.instance]
        text = texts.review_catalog_missing.format(subject=subject, field=absent[0])
    elif error.validator == "additionalProperties":
        named = error.schema.get("properties", {})
        extra = sorted(name for name in error.instance if name not in named)
        text = texts.review_catalog_unknown_field.format(subject=subject, field=extra[0])
    else:
        field = next((part for part in reversed(path) if isinstance(part, str)), "")
        rule = error.schema.get("description") or texts.review_catalog_see_schema
        text = texts.review_catalog_bad_field.format(subject=subject, field=field, rule=rule)
    return RoadmapReviewError(texts.review_catalog_refused.format(path=source, reason=text))


def _validate(source: Path, document: Any) -> None:
    """Validate `document` against the schema, raising on the first error."""
    # jsonschema ships no type information.
    from jsonschema import Draft202012Validator  # type: ignore[import-untyped]
    from jsonschema.exceptions import best_match  # type: ignore[import-untyped]

    schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
    error = best_match(Draft202012Validator(schema).iter_errors(document))
    if error is not None:
        raise _schema_refusal(source, document, error)


def _check_programs(source: Path, fact: CatalogFact) -> None:
    """Refuse a jq program of `fact` that does not compile."""
    import jq

    for field, program in (("value", fact.value), ("n", fact.n)):
        if program is None:
            continue
        try:
            jq.compile(program, args=dict.fromkeys(PROGRAM_ARGUMENTS, ""))
        except ValueError as error:
            reason = MESSAGES.roadmap.review_catalog_bad_program.format(
                subject=MESSAGES.roadmap.review_catalog_fact.format(id=fact.id),
                field=field,
                error=str(error).splitlines()[0],
            )
            raise RoadmapReviewError(
                MESSAGES.roadmap.review_catalog_refused.format(path=source, reason=reason)
            ) from error


def _matchers(query: str, at: int) -> str | None:
    """The label matchers in the braces at `at` (after spaces), or None when no braces are there.
    A brace in a quoted label value does not end the selector."""
    at = len(query) - len(query[at:].lstrip())
    if not query.startswith("{", at):
        return None
    quoted = escaped = False
    for index in range(at + 1, len(query)):
        char = query[index]
        if escaped:
            escaped = False
        elif char == "\\":
            escaped = quoted
        elif char == '"':
            quoted = not quoted
        elif char == "}" and not quoted:
            return query[at + 1 : index]
    return None


def unscoped_service_metric(query: str) -> str | None:
    """The first Service metric of `query` whose own selector holds no `repo="{repo}"`, or None."""
    for found in _SERVICE_METRIC.finditer(query):
        matchers = _matchers(query, found.end())
        if matchers is None or not _REPO_MATCHER.search(matchers):
            return found.group()
    return None


def unscoped_workload_metric(query: str, base: str | None = None) -> tuple[str, str] | None:
    """The field, `query` or `base`, that holds no matcher `namespace=~"{namespaces}"`, and the
    first label `namespace` or `pod` that a `by (...)` or `on (...)` clause of `query` names; or
    None. The probe of `base` tells whether an empty answer of `query` is "none", so it reads the
    same namespaces. A fixed namespace alone does not scope the fact (#10853)."""
    labels = (
        label.strip()
        for clause in _GROUPING.finditer(query)
        for label in clause.group(1).split(",")
    )
    label = next((label for label in labels if label in _WORKLOAD_LABELS), None)
    if label is None:
        return None
    for field, text in (("query", query), ("base", base)):
        if text is not None and not _NAMESPACE_MATCHER.search(text):
            return field, label
    return None


def unqueried_base(query: str, base: str) -> str | None:
    """The base metric, the leading metric name of `base`, when `query` does not name it as a
    whole metric name; else None. A name inside a longer name, such as `x_total_bucket` for
    `x_total`, does not count."""
    found = _METRIC_NAME.match(base)
    metric = found.group() if found else base
    whole = re.compile(f"(?<!{_NAME_CHAR}){re.escape(metric)}(?!{_NAME_CHAR})")
    return None if whole.search(query) else metric


def _fact(source: Path, entry: Mapping[str, Any]) -> CatalogFact:
    shape = entry.get("shape")
    return CatalogFact(
        id=entry["id"],
        reader=ReaderKind(entry["reader"]),
        section=entry["section"],
        query=entry["query"],
        unit=entry["unit"],
        definition=entry["definition"],
        value=entry.get("value"),
        n=entry.get("n"),
        shape=None if shape is None else Shape(shape),
        requires=tuple(entry.get("requires", ())),
        retention_days=_days(entry.get("retention")),
        newest_first=entry.get("newest_first"),
        base=entry.get("base"),
        base_reason=entry.get("base_reason"),
        not_before=_first_time(source, entry),
        no_series_reason=entry.get("no_series_reason"),
        since=_first_time(source, entry, field="since"),
    )


def _scope_refusal(fact: CatalogFact) -> str | None:
    """The reason to refuse `fact` for its scope, or None: a Service metric with no repository
    matcher, or a `rows` fact that names the workloads of all namespaces."""
    texts = MESSAGES.roadmap
    subject = texts.review_catalog_fact.format(id=fact.id)
    for field, text in (("query", fact.query), ("base", fact.base)):
        if text is not None and (metric := unscoped_service_metric(text)) is not None:
            return texts.review_catalog_unscoped_metric.format(
                subject=subject, field=field, metric=metric
            )
    if fact.shape is Shape.ROWS and (found := unscoped_workload_metric(fact.query, fact.base)):
        field, label = found
        return texts.review_catalog_unscoped_workload.format(
            subject=subject, field=field, label=label
        )
    return None


def _base_refusal(fact: CatalogFact) -> str | None:
    """The reason to refuse `fact` when its base metric is not a metric of its query and the fact
    gives no `base_reason`, or None."""
    if fact.base is None or fact.base_reason is not None:
        return None
    if (metric := unqueried_base(fact.query, fact.base)) is None:
        return None
    return MESSAGES.roadmap.review_catalog_base_not_queried.format(
        subject=MESSAGES.roadmap.review_catalog_fact.format(id=fact.id), metric=metric
    )


def _cross_checked(source: Path, catalog: Catalog) -> Catalog:
    """Refuse two facts with one id, an unlisted section, a pair that names no fact, a Service
    metric of no repository, a `rows` fact of the workloads of all namespaces and a base metric
    that the query does not read."""
    texts = MESSAGES.roadmap
    sections = {section.id for section in catalog.sections}
    seen: set[str] = set()
    for fact in catalog.facts:
        subject = texts.review_catalog_fact.format(id=fact.id)
        if fact.id in seen:
            reason = texts.review_catalog_duplicate.format(subject=subject)
        elif fact.section not in sections:
            reason = texts.review_catalog_unknown_section.format(
                subject=subject, section=fact.section
            )
        else:
            seen.add(fact.id)
            continue
        raise RoadmapReviewError(texts.review_catalog_refused.format(path=source, reason=reason))
    for pair in catalog.disagreements:
        for named in (pair.left, pair.right):
            if named not in seen:
                reason = texts.review_catalog_unknown_fact.format(pair=pair.id, fact=named)
                raise RoadmapReviewError(
                    texts.review_catalog_refused.format(path=source, reason=reason)
                )
    for fact in catalog.facts:
        _check_programs(source, fact)
        if (refusal := _scope_refusal(fact) or _base_refusal(fact)) is not None:
            raise RoadmapReviewError(
                texts.review_catalog_refused.format(path=source, reason=refusal)
            )
    return catalog


def load_catalog(path: Path = CATALOG_FILE) -> Catalog:
    """The catalog at `path`, validated against its schema and its cross references."""
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        reason = str(error).splitlines()[0] if str(error) else type(error).__name__
        raise RoadmapReviewError(
            MESSAGES.roadmap.review_catalog_refused.format(path=path, reason=reason)
        ) from error
    _validate(path, document)
    catalog = Catalog(
        sections=tuple(Section(**entry) for entry in document["sections"]),
        readers={
            kind: ReaderRules(
                _days(rules.get("retention")),
                tuple(rules.get("requires", ())),
                since=_first_time(path, rules, field="since"),
            )
            for kind, rules in document["readers"].items()
        },
        facts=tuple(_fact(path, entry) for entry in document[_FACTS]),
        disagreements=tuple(Agreement(**entry) for entry in document["disagreements"]),
        colors=dict(document.get("colors", {})),
    )
    return _cross_checked(path, catalog)


def utc_text(moment: datetime) -> str:
    """`moment` in UTC, as `2026-11-11T14:51:23Z`."""
    return moment.astimezone(UTC).strftime(_TIME)


def namespace_labels_query(repo: str | None) -> str:
    """The read of the namespaces that carry the labels `roadmap.devops-cli/owner` and
    `roadmap.devops-cli/repo` of `repo` (ADR 0022, #10659). With no `repo`, as in a dry run with
    no repository, each label value is a named placeholder."""
    from devops_cli.github.repo_ref import RepoRef

    if repo is None:
        texts = MESSAGES.roadmap.review_placeholders
        owner, name = texts["owner_label"], texts["repo_label"]
    else:
        ref = RepoRef(repo)
        owner, name = ref.owner_label, ref.repo_label
    return (
        f'kube_namespace_labels{{label_roadmap_devops_cli_owner="{owner}",'
        f'label_roadmap_devops_cli_repo="{name}"}}'
    )


def namespaces_value(namespaces: Iterable[str]) -> str:
    """The value of `{namespaces}`: the namespaces of the review joined with `|`, the alternation
    of a matcher `namespace=~"{namespaces}"`. With no namespace, the value is the named
    placeholder of a dry run. The review sends no query with no namespace, and the matcher
    `namespace=~""` also matches a series with no namespace label (#10853)."""
    return "|".join(namespaces) or MESSAGES.roadmap.review_placeholders["namespaces"]


def window_placeholders(
    window: ReviewWindow, repo: str, namespaces: Iterable[str]
) -> dict[str, str]:
    """The value of each placeholder for `window` of `repo`: the UTC times, the length of the
    window in whole seconds, the two commits, the repository as `owner/name`, the values of its
    labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo`, and the project `namespaces`
    joined with `|`."""
    from devops_cli.github.repo_ref import RepoRef

    ref = RepoRef(repo)
    seconds = int((window.end - window.start).total_seconds())
    return {
        "start": utc_text(window.start),
        "end": utc_text(window.end),
        "range": f"{seconds}s",
        "base": window.base_sha,
        "head": window.head_sha,
        "repo": repo,
        "owner_label": ref.owner_label,
        "repo_label": ref.repo_label,
        "namespaces": namespaces_value(namespaces),
    }


def render_query(template: str, values: Mapping[str, str]) -> str:
    """`template` with each of the nine placeholders replaced by its value in `values`; every
    other brace stays."""
    return _PLACEHOLDER.sub(lambda match: values[match.group(1)], template)
