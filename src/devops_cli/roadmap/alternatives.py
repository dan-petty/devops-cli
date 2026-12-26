"""`devops roadmap alternatives` (#2650): for each open item, one agent run asks which open,
maintained tool or library covers the item's need, in whole or in part.

**Selection.** An open Item with Status New or Ready, whose author has write access, is taken.
A round takes the items with no check, the highest priority first and then the lowest number first,
and no other item while one has no check (#9817). Only a round with no such item takes the items whose last check is older than
`roadmap.alternatives.recheck_days` or whose text changed since, oldest check first. The cap of a round is
`roadmap.alternatives.first_pass_limit` while an item has no check and
`roadmap.alternatives.limit` after. An item of no skip class is also due when the hash of the ADRs
that its check read differs from the hash of the ADRs at HEAD, or its check recorded none (#4661). `--limit` replaces both for a run.
An item whose last check failed less than `roadmap.alternatives.retry_days` ago is
left out, or less than 1 hour ago for the first failures of the infrastructure
(`devops_cli.roadmap.alternatives_retry`, #11686). `--item` checks the one item it names whenever it is open.

**Skip classes.** A fixed rule, not the model, names the items that need no model (#2946): a
title of the Conventional Commit type `test`, `docs`, `refactor`, `chore`, `ci` or `perf`, and a
`fix` whose body holds a Python traceback. Such an item gets the verdict `not-applicable` with its
class, and the job makes no model call and no web search for it. The reference step sends the rule
queries of its body only (#4672).

**The run.** For every other item, `investigate` of refine's investigation runs the agent with
three tools: a web search, a GitHub repository read and a deps.dev package read. A reply
that follows no answered search gets one more turn to search; the job refuses a second reply that
follows no answered search, and refuses `not-applicable` from the model. A tool verdict that names a
tool whose facts no tool read gets one more turn to read them (#10762). The tools are the only sources. They
keep the URLs they returned, the facts they read and the searches they ran, and the job writes
those into the record: the model writes only the verdict, its reason, the URL of the tool, and what it
covers and lacks. The job refuses a reply that cites a URL no tool returned, and sets `maintained` from
the facts. A failed model call, a stopped run or a refused reply skips its item, and the others are
written. The run fails, naming each skipped item, only when it tried items and checked none.
Rejected credentials stop the run at the first item.

**The ADRs and the item (#3505).** Once for a run, the job reads each ADR of `docs/adr/` that is in
force (#5225): its number, its title, the ADRs that amend it and its `Considered Options` section.
The front matter of an ADR holds its status: an ADR that is not accepted, or that another ADR
supersedes, is left out. The request holds the
entries as `decisions`, newest first, cut by whole entries to a token cap. A warning names each ADR
that the cut leaves out. The model proposes the verdict `rejected` with `adr`, the number of the
ADR that rejected the tool. It proposes the verdict `in-use` with `in_use`, when the item already
names the tool. Both go with the tool of a `covers` or `partly` verdict and with `tool_name`, the
name that the ADR or the item writes for it. The job gives `rejected` when the ADR is one that the
model saw and only its rejected options name the tool (#4661). It gives `in-use` when the title or
the body of the item, outside the job's block and refine's section, names the tool. A name of one word counts
only in a code span, a link or strong emphasis. The job drops a proposal that it cannot confirm,
and the verdict of the reply stays. The model cannot give `rejected` or `in-use` as its verdict:
it gets one more turn, and then the job refuses the reply. Refine asks no question for either.

**The tools in use (#4661).** Once for a run that checks an item of no skip class, the job reads
the inventory of the repository (`devops_cli.roadmap.inventory`): the SBOM of its dependency graph
and, when the run has a clone, its deployed paths. A `covers` or `partly` tool that the inventory
holds gives `in-use` with no proposal of the model, after `rejected`. A failed read of deps.dev
skips the item. A check records the canonical id of its tool and the hash of the ADRs it read.

**Writes.** With `--confirm` a check replaces the job's block in the body and records
`alternatives.*` in the job record. It changes no label and closes no issue. The block holds the
current result: the date, the verdict, the skip class, the basis of a verdict of the job, the tool
on one line, the model's reason, and what the tool covers and lacks (#2944, #6195). When the result
changed, a check of an item that is no skip class also posts one comment that carries
`CONST_ROADMAP_ALTERNATIVES_COMMENT_MARKER`: the event. It says that the result in the block
changed and what it was before, and one block that GitHub shows closed holds every tool whose facts
the run read, each search with its number of results, and every source of the reply (#6168,
#6177). The comment repeats no line of the block. The prompt asks for a brief reply; the job
refuses no reply for its length and cuts no text or list of it. A check adds a comment and never
changes an earlier one. A comment after the job's last one reaches the next check as a reply. A skipped item gets only the
`alternatives.failed_*` and `alternatives.infra_failures*` keys in its job record; a written check
clears them.

**References (#4672).** After the verdict of an item, the reference step
(`devops_cli.roadmap.references`) searches public code for reference implementations and takes
the official documentation among the sources of the check. Its queries are the rule queries of the
item body and at most 3 `reference_queries` of the same model reply, so it makes no generative
call. `roadmap.alternatives.references` is its mode. `off` runs nothing. `plan` writes the
verified links to the log and counts them. `on` writes at most 3 permalinks and 3 documentation
links in the block and in the comment of the check, and records them in `alternatives.refs`. The
step fails soft: with no link, the check writes its verdict as before. A step that failed, and a
step in mode `plan` or `off`, leave the links of an earlier check in the block and in the record. A
change of the links alone is no change of the result, so it posts no comment.

**The brain digest (#4682).** Before its one model call, the check of an item of no skip class
reads the digest of the item from the brain index (`devops_cli.roadmap.brain_digest`): its near
items, each with the date of its check, its verdict, its tool and the ADRs in force that reject the
tool, at most 2,000 tokens. The request holds the digest as `brain` only when it is not empty. A
written check records the ids of the brain entries that the digest used in
`alternatives.brain_used`. `roadmap.brain.digest` `off` reads no brain, and a brain that is not
configured or does not answer gives an empty digest: the check runs as before.

The check is off when the repository is private, its visibility cannot be read, or no search
provider is configured: a verdict `none` would then say that no tool exists when none was looked for.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Mapping, Sequence
from contextlib import ExitStack
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final, cast
from urllib.parse import quote

import httpx2
from cachetools import cached
from packaging.utils import canonicalize_name
from pydantic import BaseModel, Field, TypeAdapter, ValidationError
from pydantic_ai import Tool
from pydantic_ai.messages import ToolReturn

from devops_cli.ai.client.factory import get_task_model
from devops_cli.ai.client.models import AIClientError, AICredentialsError
from devops_cli.ai.client.structured import StructuredReply
from devops_cli.ai.context_budget import truncate_to_token_limit
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.ai.web_search import normalize_url
from devops_cli.config.constants import (
    CONST_ROADMAP_ALTERNATIVES_COMMENT_MARKER,
    CONST_ROADMAP_ALTERNATIVES_END_MARKER,
    CONST_ROADMAP_ALTERNATIVES_FAST_LIMIT,
    CONST_ROADMAP_ALTERNATIVES_MAINTAINED_DAYS,
    CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS,
    CONST_ROADMAP_ALTERNATIVES_MAX_BODY_TOKENS,
    CONST_ROADMAP_ALTERNATIVES_MAX_FACT_READS,
    CONST_ROADMAP_ALTERNATIVES_MAX_SEARCHES,
    CONST_ROADMAP_ALTERNATIVES_REFERENCE_MAX_CODE_SEARCHES,
    CONST_ROADMAP_ALTERNATIVES_REFUSED_ERROR,
    CONST_ROADMAP_ALTERNATIVES_SEARCH_RESULTS,
    CONST_ROADMAP_ALTERNATIVES_SETTLE_SECONDS,
    CONST_ROADMAP_ALTERNATIVES_START_MARKER,
    CONST_ROADMAP_PAGE_FETCH_MAX,
    CONST_ROADMAP_REFINE_MAX_REPLIES,
    CONST_ROADMAP_REFINE_MAX_REPLY_TOKENS,
    CONST_ROADMAP_STATUS_NEW,
    CONST_ROADMAP_STATUS_READY,
    CONST_ROADMAP_URGENT_PRIORITIES,
    CONST_VALKEY_BRAIN_PREFIX,
)
from devops_cli.config.defaults import (
    DEFAULT_BRAIN_FACT_TTL_SECONDS,
    DEFAULT_DEPS_DEV_PACKAGE_URL,
    DEFAULT_DEPS_DEV_PAGE_URL,
    DEFAULT_DEPS_DEV_TIMEOUT_SECONDS,
    DEFAULT_DEPS_DEV_VERSION_URL,
    DEFAULT_ROADMAP_ALTERNATIVES_ADR_CONFLICTS,
    RowMode,
)
from devops_cli.config.settings import load_settings
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.git import (
    GitHubNotAnIssueError,
    GitHubOperationError,
    GitHubRateLimitError,
)
from devops_cli.exceptions.roadmap import RoadmapAlternativesError
from devops_cli.github.repo_ref import is_repository_name
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client
from devops_cli.lang import MESSAGES
from devops_cli.project.profile import resolve_profile
from devops_cli.roadmap.adr import (
    Adr,
    confirm_adr_conflict,
    fit_to_budget,
    item_names_tool,
    read_adrs,
    rejects,
)
from devops_cli.roadmap.adr_conflict_asked import ConflictCase, conflict_asked_of
from devops_cli.roadmap.agent_run import error_answer
from devops_cli.roadmap.alternatives_reply_fixable import REPLY_FIXABLE, load_fixable_codes
from devops_cli.roadmap.alternatives_retry import (
    cleared_class_marks,
    failure_class_marks,
    retry_at,
    retry_delay,
)
from devops_cli.roadmap.ask_tools import ResearchAsk, ResearchToolset, research_ask
from devops_cli.roadmap.body_hash import (
    block_marker_spans,
    close_blocks_before_markers,
    close_open_block,
    extract_section_and_outside,
    hash_text,
    job_block_bounds,
)
from devops_cli.roadmap.brain_digest import (
    DIGEST_KEY,
    REQUEST_INDENT,
    BrainDigest,
    digest_index,
    read_digest,
)
from devops_cli.roadmap.brain_index import BrainIndex
from devops_cli.roadmap.claim import claimed_by
from devops_cli.roadmap.commit_title import commit_type
from devops_cli.roadmap.decision_point import Mode, ResolverChain, chain_of
from devops_cli.roadmap.decision_step import Band
from devops_cli.roadmap.failure import FailureClass, failure_class_of
from devops_cli.roadmap.inventory import (
    SOURCE_REPO,
    Inventory,
    canonical_id,
    project_of,
    read_inventory,
    source_project,
)
from devops_cli.roadmap.item_comments import (
    AlternativesJobForm,
    FittedComments,
    HeldComment,
    fit_comments,
    held_comments,
)
from devops_cli.roadmap.item_trace import end_item_span, item_span
from devops_cli.roadmap.job_result import (
    INFRA_CLASSES,
    RoadmapJob,
    attempt_context,
    log_job_result,
)
from devops_cli.roadmap.page_fetch import TOOLSET_ALTERNATIVES, PageFetch, named_urls
from devops_cli.roadmap.references.mcp_provider import configured_optional_providers
from devops_cli.roadmap.references.providers import Result, count
from devops_cli.roadmap.references.relevance import relevance_of
from devops_cli.roadmap.references.step import (
    ReferenceRequest,
    References,
    ReferenceStep,
    open_reference_step,
    recorded_references,
)
from devops_cli.roadmap.refine.refine import (
    comments_without_jobs,
    priority_rank,
    replies_after_marker,
    sanitize_text,
    web_search_of,
)
from devops_cli.roadmap.refine.refine_investigation import (
    InvestigationStopped,
    cited_web_search,
    investigate,
    task_window,
)
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    CommentJob,
    CommentKind,
    CommentTarget,
    GitHubState,
    IssueComment,
    Item,
    ItemField,
    JobComment,
    RoadmapStore,
    Verdict,
    as_utc,
    family_prefix,
)
from devops_cli.roadmap.trust import is_trusted, trusted_replies
from devops_cli.telemetry.instruments import (
    BRAIN_FIRST_READS_TOTAL,
    ROADMAP_ALTERNATIVES_OLDEST_CHECK_AGE,
    ROADMAP_ALTERNATIVES_SEARCHES,
    ROADMAP_ALTERNATIVES_TOTAL,
    ROADMAP_ALTERNATIVES_UNCHECKED_ITEMS,
    emit,
)
from devops_cli.valkey.tiered import TieredMapping

logger = logging.getLogger(__name__)

_PROMPT = "roadmap_alternatives.md"

# The skip classes (#2946): the Conventional Commit types whose items ask for no tool, and a `fix`
# of an internal defect, which a Python traceback in the body shows.
_SKIP_COMMIT_TYPES: tuple[str, ...] = ("test", "docs", "refactor", "chore", "ci", "perf")
_STACK_TRACE_TEXT = "Traceback (most recent call last)"
_STACK_TRACE_CLASS = "fix-with-stack-trace"
_FIX_TYPE = "fix"

# ── The reply ─────────────────────────────────────────────────────────────────


_TOOL_VERDICTS = frozenset({Verdict.COVERS, Verdict.PARTLY})
# The verdicts that the model cannot give. The job sets `not-applicable` for a skip class, and it
# sets `rejected` and `in-use` when it confirms what the model says in `adr` and `in_use` (#3505).
_JOB_VERDICTS = frozenset({Verdict.NOT_APPLICABLE, Verdict.REJECTED, Verdict.IN_USE})


class AdrConflict(StructuredReply):
    """A rejected ADR option that the item's request appears to ask for (#5514)."""

    adr: int
    option: str = Field(min_length=1)
    quote: str = Field(min_length=1)


class AlternativesReply(StructuredReply):
    """The model's reply. The license, the dates, whether the tool is maintained and the searches
    that ran are the job's to write, so the reply holds none of them. The model proposes the verdict
    `rejected` with `adr`, the number of the ADR that rejected the tool of a `covers` or `partly`
    verdict, and the verdict `in-use` with `in_use`, when the item already names that tool.
    `tool_name` is the name that the ADR or the item writes for the tool. The job confirms each
    proposal against the text, and keeps the verdict of the reply when it cannot (#3505).
    `reason` is the reason of the verdict (#2944). The prompt asks for a brief reply, and the schema
    sets no length: a long reply is written whole (#6168). `reference_queries` are the code search
    queries of the reference step, of which the job sends at most 3 (#4672)."""

    verdict: Verdict
    reason: str = Field(min_length=1)
    tool_url: str | None = None
    tool_name: str | None = None
    adr: int | None = None
    in_use: bool = False
    covers: list[str] = Field(default_factory=list)
    lacks: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    reference_queries: list[str] = Field(default_factory=list)
    adr_conflict: AdrConflict | None = None


# ── The facts a tool read ─────────────────────────────────────────────────────


@dataclass(frozen=True)
class ToolFacts:
    """What a fact tool read of one tool: `last_activity` is the last push of a repository, or the
    publish date of the default version of a package. `project` is the GitHub project of the tool,
    the deps.dev project key of a repository or of the source that a package names (#4661)."""

    name: str
    url: str
    license: str | None
    last_activity: datetime | None
    archived: bool = False
    project: str | None = None

    def maintained(self, now: datetime) -> bool:
        """Whether the tool is not archived and was active within
        `CONST_ROADMAP_ALTERNATIVES_MAINTAINED_DAYS`."""
        if self.archived or self.last_activity is None:
            return False
        return now - self.last_activity <= timedelta(
            days=CONST_ROADMAP_ALTERNATIVES_MAINTAINED_DAYS
        )


# The deps.dev package system of each package URL type that the tool reads.
_DEPS_DEV_SYSTEMS: Final[dict[str, str]] = {
    "pypi": "PYPI",
    "cargo": "CARGO",
    "npm": "NPM",
    "golang": "GO",
    "maven": "MAVEN",
    "nuget": "NUGET",
    "gem": "RUBYGEMS",
}
_NO_NAME_CHARS = frozenset(" ?#\\")


class _DepsDevVersionKey(BaseModel):
    name: str = ""
    version: str = ""


class _DepsDevListedVersion(BaseModel):
    """One version in the package record of deps.dev."""

    version_key: _DepsDevVersionKey = Field(validation_alias="versionKey")
    is_default: bool = Field(default=False, validation_alias="isDefault")


class _DepsDevPackageRecord(BaseModel):
    """The package record of `api.deps.dev/v3/systems/<system>/packages/<name>`."""

    versions: list[_DepsDevListedVersion] = Field(default_factory=list)

    @property
    def default(self) -> _DepsDevVersionKey | None:
        return next((v.version_key for v in self.versions if v.is_default), None)


class _DepsDevProject(BaseModel):
    project_key: dict[str, str] = Field(default_factory=dict, validation_alias="projectKey")
    relation_type: str = Field(default="", validation_alias="relationType")


class _DepsDevLink(BaseModel):
    label: str = ""
    url: str = ""


class _DepsDevVersion(BaseModel):
    """The record of one version, as `api.deps.dev/v3/systems/<system>/packages/<name>/versions/
    <version>` gives it."""

    published_at: datetime | None = Field(default=None, validation_alias="publishedAt")
    licenses: list[str] = Field(default_factory=list)
    links: list[_DepsDevLink] = Field(default_factory=list)
    related_projects: list[_DepsDevProject] = Field(
        default_factory=list, validation_alias="relatedProjects"
    )

    @property
    def project(self) -> str | None:
        """The GitHub project that the version names as its source: a related project of the
        relation `SOURCE_REPO` first, then a link with that label, then any other link (#4661).
        A string that is no URL names no project."""
        related = sorted(self.related_projects, key=lambda p: p.relation_type != SOURCE_REPO)
        links = sorted(self.links, key=lambda link: link.label != SOURCE_REPO)
        return source_project(
            [
                *(f"https://{project.project_key.get('id', '')}" for project in related),
                *(link.url for link in links),
            ]
        )


class _DepsDevPackage(BaseModel):
    """What the deps.dev read of one package keeps: the default version, its license and its
    publish date, and the GitHub project it names as its source."""

    name: str
    version: str
    license: str | None = None
    published_at: datetime | None = None
    project: str | None = None


# The package facts of the process and of the cache Valkey, by the system and the canonical name of
# the package (#4668). deps.dev answers each client the same, so the facts are shared for 24 hours.
_DEPS_DEV_PACKAGE_FACTS: TieredMapping[_DepsDevPackage | None] = TieredMapping(
    f"{CONST_VALKEY_BRAIN_PREFIX}:fact:deps-dev-package",
    TypeAdapter(_DepsDevPackage | None),
    ttl=DEFAULT_BRAIN_FACT_TTL_SECONDS,
)


def _package_key(system: str, name: str) -> str:
    """The cache key of a package: a PyPI package by its canonical name, any other by its name."""
    return f"{system}/{canonicalize_name(name) if system == 'PYPI' else name}"


def _get(url: str) -> httpx2.Response:
    with http_client(EgressLevel.PUBLIC) as client:
        return client.get(url, timeout=DEFAULT_DEPS_DEV_TIMEOUT_SECONDS)


@cached(_DEPS_DEV_PACKAGE_FACTS, key=_package_key)
def _read_deps_dev_package(system: str, name: str) -> _DepsDevPackage | None:
    """The default version of package `name` of `system` as deps.dev gives it, or None when deps.dev
    has no such package or no default version of it. Raises on any other failed read. The read goes
    through the fact cache of the project brain (#4668): a package that a process or another pod
    read in the last 24 hours, in any spelling of its name, sends no request, and a failed read
    keeps nothing."""
    response = _get(DEFAULT_DEPS_DEV_PACKAGE_URL.format(system=system, name=quote(name, safe="")))
    if response.status_code == httpx2.codes.NOT_FOUND:
        return None
    response.raise_for_status()
    default = _DepsDevPackageRecord.model_validate_json(response.content).default
    if default is None:
        return None
    response = _get(
        DEFAULT_DEPS_DEV_VERSION_URL.format(
            system=system,
            name=quote(name, safe=""),
            version=quote(default.version, safe=""),
        )
    )
    response.raise_for_status()
    version = _DepsDevVersion.model_validate_json(response.content)
    return _DepsDevPackage(
        name=default.name or name,
        version=default.version,
        license=", ".join(version.licenses) or None,
        published_at=version.published_at,
        project=version.project,
    )


def _is_package_name(name: str) -> bool:
    """Whether `name` is a package name that goes in one URL path segment: not empty, printable
    ASCII, with no space, `?`, `#` or `\\`, and with no `..` segment."""
    return (
        bool(name)
        and name.isascii()
        and name.isprintable()
        and not _NO_NAME_CHARS & set(name)
        and ".." not in name.split("/")
    )


def package_systems_of(inventory: Inventory | None, source: Path | None) -> tuple[str, ...]:
    """The deps.dev package systems of the repository, in name order: the systems of the project
    profile of the clone at `source` when the run has one, and the system of the package URL type
    of each package key of `inventory`, which every round reads. A type that is no deps.dev system
    adds none (#4654)."""
    systems: set[str] = set()
    if source is not None:
        systems.update(resolve_profile(source).profile.package_systems)
    if inventory is not None:
        kinds = (key.partition(":")[0] for key in inventory.packages)
        systems.update(_DEPS_DEV_SYSTEMS[kind] for kind in kinds if kind in _DEPS_DEV_SYSTEMS)
    return tuple(sorted(systems))


def alternatives_prompt(systems: Sequence[str]) -> str:
    """The task prompt of the check, with the package `systems` of the repository, or `none`."""
    return load_task_prompt(_PROMPT).replace("{{package_systems}}", ", ".join(systems) or "none")


def _day(moment: datetime | None) -> str:
    return moment.date().isoformat() if moment else MESSAGES.roadmap.alternatives_never


def _yes_no(answer: bool) -> str:
    texts = MESSAGES.roadmap
    return texts.alternatives_yes if answer else texts.alternatives_no


@dataclass(frozen=True)
class Search:
    """One search that a provider answered: its query, and how many results with an http or https
    URL it returned. A search with no result is an answer. A search that no provider answered, and
    a refused query, are not recorded (#2944, #4044)."""

    query: str
    results: int


@dataclass
class AlternativesTools(ResearchToolset):
    """The tools of one item's check. `search_web` runs at most
    `CONST_ROADMAP_ALTERNATIVES_MAX_SEARCHES` searches, and the two fact tools make at most
    `CONST_ROADMAP_ALTERNATIVES_MAX_FACT_READS` reads together. A tool answers a failed read, or a
    read over its limit, as text, so no argument the model sends can stop the run; a spent GitHub
    quota still stops it. The tools keep what they return: the URLs a source may cite, the facts
    by URL, and the answered searches.
    """

    store: RoadmapStore | None = None
    allowed_urls: set[str] = field(default_factory=set)
    # Each URL that a search returned, as the provider gave it, by its normalized form (#4672).
    given_urls: dict[str, str] = field(default_factory=dict)
    facts: dict[str, ToolFacts] = field(default_factory=dict)
    searches: list[Search] = field(default_factory=list)
    search_calls: int = 0
    fact_reads: int = 0
    pages: PageFetch | None = None
    adrs: Sequence[Adr] | None = None
    research: ResearchAsk | None = None

    def __post_init__(self) -> None:
        if self.research is None and self.pages is not None:
            self.research = research_ask(self.pages, TOOLSET_ALTERNATIVES)

    @property
    def queries(self) -> list[str]:
        """The query of each answered search."""
        return [search.query for search in self.searches]

    def search_web(self, query: str) -> str:
        """Search the web. Cite a result by its URL.

        Args:
            query: A short search query.
        """
        if self.search_calls >= CONST_ROADMAP_ALTERNATIVES_MAX_SEARCHES:
            return MESSAGES.roadmap.alternatives_search_limit
        self.search_calls += 1
        found: set[str] = set()
        answer = cited_web_search(
            query,
            found,
            results=CONST_ROADMAP_ALTERNATIVES_SEARCH_RESULTS,
        )
        if answer.answered:
            self.searches.append(Search(query, len(found)))
        self.allowed_urls |= {normalize_url(url) for url in found}
        self.given_urls.update({normalize_url(url): url for url in found})
        if self.pages is not None:
            self.pages.offer(found)
        return answer.text

    def fetch_page(self, url: str) -> ToolReturn:
        """Read the text of a web page. Use a URL that `search_web` returned, or that the issue
        names. Cite the source URL and the fetch date that the answer gives.

        Args:
            url: The https URL of the page.
        """
        if self.pages is None:
            return error_answer("Page fetch is off.")
        answer = self.pages.fetch(url)
        self.allowed_urls |= self.pages.fetched
        return answer

    def github_repository(self, name: str) -> str:
        """Read the facts of a GitHub repository: its license, last push, whether it is archived,
        its stars and its latest release.

        Args:
            name: The repository as `owner/name`.
        """
        texts = MESSAGES.roadmap
        if self.store is None:
            return texts.alternatives_read_failed.format(error="NoGitHubStore")
        if not is_repository_name(name):
            return texts.alternatives_bad_repository
        if self._spent():
            return texts.alternatives_fact_limit
        try:
            repository = self.store.repository_facts(name)
        except GitHubRateLimitError:
            raise
        except GitHubOperationError as exc:
            logger.warning(
                "The read of the repository %s for the alternatives check failed: %s",
                name,
                exc,
                exc_info=True,
            )
            return texts.alternatives_read_failed.format(error=type(exc).__name__)
        if repository is None:
            return texts.alternatives_no_repository.format(name=name)
        self._learn(
            ToolFacts(
                name=repository.full_name,
                url=normalize_url(repository.url),
                license=repository.license,
                last_activity=repository.pushed_at,
                archived=repository.archived,
                project=project_of(repository.url),
            )
        )
        released = (
            f"{repository.latest_release} ({_day(repository.released_at)})"
            if repository.latest_release
            else texts.alternatives_no_release
        )
        return "\n".join(
            [
                repository.url,
                texts.alternatives_fact_license.format(
                    license=repository.license or texts.alternatives_not_stated
                ),
                texts.alternatives_fact_push.format(date=_day(repository.pushed_at)),
                texts.alternatives_fact_archived.format(answer=_yes_no(repository.archived)),
                texts.alternatives_fact_stars.format(stars=repository.stars),
                texts.alternatives_fact_release.format(release=released),
            ]
        )

    def deps_dev_package(self, system: str, name: str) -> str:
        """Read the facts of a package from deps.dev: the license, the latest version and the
        publish date of its default version.

        Args:
            system: The package system: PYPI, CARGO, NPM, GO, MAVEN, NUGET or RUBYGEMS.
            name: The package name as its system spells it, such as `httpx` or `@types/node`.
        """
        texts = MESSAGES.roadmap
        system = system.strip().upper()
        if system not in _DEPS_DEV_SYSTEMS.values() or not _is_package_name(name):
            return texts.alternatives_bad_package
        if self._spent():
            return texts.alternatives_fact_limit
        try:
            package = _read_deps_dev_package(system, name)
        except (httpx2.HTTPError, ValueError) as exc:
            logger.warning(
                "A deps.dev package read of the alternatives check failed: %s.", type(exc).__name__
            )
            return texts.alternatives_read_failed.format(error=type(exc).__name__)
        if package is None:
            return texts.alternatives_no_package.format(name=name, system=system)
        url = DEFAULT_DEPS_DEV_PAGE_URL.format(system=system.lower(), name=quote(name, safe=""))
        self._learn(
            ToolFacts(
                name=package.name,
                url=normalize_url(url),
                license=package.license,
                last_activity=package.published_at,
                project=package.project,
            )
        )
        return "\n".join(
            [
                url,
                texts.alternatives_fact_license.format(
                    license=package.license or texts.alternatives_not_stated
                ),
                texts.alternatives_fact_version.format(version=package.version),
                texts.alternatives_fact_published.format(date=_day(package.published_at)),
            ]
        )

    def _spent(self) -> bool:
        """Whether the fact reads are spent; if not, counts one more."""
        if self.fact_reads >= CONST_ROADMAP_ALTERNATIVES_MAX_FACT_READS:
            return True
        self.fact_reads += 1
        return False

    def _learn(self, facts: ToolFacts) -> None:
        self.facts[facts.url] = facts
        self.allowed_urls.add(facts.url)
        if self.pages is not None:
            self.pages.offer([facts.url])

    def read_adr(self, number: int) -> str | ToolReturn:
        """Read the full entry of one ADR in force by its number. Use this when an older ADR in
        `decisions` appears as an `ADR NNNN: <title>` index line and may apply.

        Args:
            number: The ADR number from `decisions`.
        """
        records: Sequence[Adr]
        if self.adrs is not None:
            records = self.adrs
        elif self.store is not None:
            records = read_adrs(self.store)
        else:
            records = ()
        adr = next((candidate for candidate in records if candidate.number == number), None)
        if adr is None:
            return error_answer(f"ADR {number:04d} is not in force.")
        return adr.entry

    def tools(self) -> list[Tool[None]]:
        """The core tools of the run, plus `fetch_page` and research tools when enabled (#3890, #6203, #8544)."""
        methods: list[Callable[..., str | ToolReturn]] = [
            self.search_web,
            self.deps_dev_package,
            self.read_adr,
        ]
        if self.store is not None:
            methods.insert(1, self.github_repository)
        if self.pages is not None:
            methods.append(self.fetch_page)
        if self.research is not None:
            methods.append(self.research_lookup)
            methods.append(self.research_grep)
        return [Tool(method, takes_ctx=False) for method in methods]


# ── The check ─────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class CheckedTool:
    """The tool a check found, with the facts the job read: the model wrote none of them.
    `project` is its GitHub project, which gives its canonical id."""

    name: str
    url: str
    license: str | None
    last_activity: datetime | None
    maintained: bool
    project: str | None = None

    @property
    def canonical_id(self) -> str:
        """The id of the tool whatever its name, URL or package (#4661)."""
        return canonical_id(self.url, self.project)


@dataclass(frozen=True)
class Check:
    """One item's check, ready to write: the body with the job's block, which holds the result,
    and the comment, the event of a change of the result, empty for a skip class (#6195).
    `adr_hash` is the hash of the ADRs that the model read, none for a skip class, and
    `in_repository` says that the repository uses the tool of an `in-use` verdict (#4661).
    `reference_queries` are the queries of the model reply for the reference step, and
    `reference_sources` the sources of the reply as their tool gave them. `references` holds the
    links that the block shows. With `writes_references`, they are the links of the step, and the
    write records them: mode `on`, and a step that ran to its end or found a link. Else they are
    the links that the job record holds from an earlier check, and the write leaves the record as
    it is. `references_found` counts the links that the step verified in any mode (#4672).
    `brain_used` holds the ids of the brain entries that the digest of the check used (#4682)."""

    item: Item
    verdict: Verdict
    tool: CheckedTool | None
    covers: tuple[str, ...]
    lacks: tuple[str, ...]
    searches: tuple[Search, ...]
    sources: tuple[str, ...]
    checked_at: datetime
    body_hash: str
    new_body: str
    comment: str
    skip_class: str | None = None
    adr: int | None = None
    reason: str = ""
    considered: tuple[CheckedTool, ...] = ()
    adr_hash: str | None = None
    in_repository: bool = False
    returns: int = 0
    band: Band | None = None
    reference_queries: tuple[str, ...] = ()
    reference_sources: tuple[str, ...] = ()
    references: References = field(default_factory=References)
    writes_references: bool = False
    references_found: int = 0
    brain_used: tuple[str, ...] = ()
    tool_name: str | None = None
    tool_calls: tuple[tuple[int, tuple[tuple[str, int], ...]], ...] = ()
    lacks_unverified: bool = False
    adr_conflict: AdrConflict | None = None


@dataclass(frozen=True)
class CheckFailure:
    """An item the job skipped, and why: a failed model call, a run that ended with no reply, or a
    reply the job refused. `error_class` and `failed_at` go to the item's job record.
    `failure_class` is the class of a failed model call, which the result line logs (#4845).
    `reason_code` is the stable code of a refused reply or stopped run (#4864).
    `band` is the decision band from alternatives.reply_fixable (#4864).
    `searches` is the number of searches that a provider answered before the failure, and
    `returns` the number of times that the run sent a refused reply back to the model. The result
    line logs both (#6346)."""

    item: Item
    reason: str
    error_class: str
    failed_at: datetime
    failure_class: FailureClass | None = None
    reason_code: str | None = None
    band: Band | None = None
    searches: int = 0
    returns: int = 0
    tool_calls: tuple[tuple[int, tuple[tuple[str, int], ...]], ...] = ()


@dataclass(frozen=True)
class Coverage:
    """How far the check reaches over the items that it can take (#2950): `unchecked` counts the
    eligible items with no check, an item in the retry delay too, `takeable` counts those of them
    that a round can take now, which is the queue of the row (#9817), and `oldest_age` is the age
    of the oldest check among the eligible items, or None while none has a check."""

    unchecked: int
    oldest_age: timedelta | None
    takeable: int


@dataclass(frozen=True)
class Selection:
    """The items a run checks, the open ones it leaves because their check is current, and the
    coverage of the eligible items. `coverage` is None for a named item, which reads no scan."""

    selected: list[Item]
    current: list[Item]
    coverage: Coverage | None = None


@dataclass(frozen=True)
class AlternativesPlan:
    """A run's result. `off_reason` is set when the check is off, and then nothing else is."""

    repo: str
    checks: list[Check] = field(default_factory=list)
    failures: list[CheckFailure] = field(default_factory=list)
    current: list[Item] = field(default_factory=list)
    off_reason: str | None = None
    coverage: Coverage | None = None
    dry_run: bool = False
    requests: tuple[PlannedRequest, ...] = ()
    write_requests: tuple[PlannedRequest, ...] = ()

    @property
    def has_writes(self) -> bool:
        """Whether a run with `--confirm` writes anything: a check, or the record of a failure."""
        return bool(self.checks) or bool(self.failures) or bool(self.write_requests)

    @property
    def queue(self) -> int | None:
        """The items that the check can take now and has not checked, which the Service row records
        as its queue (#5470), or None for a plan with no coverage: a check that is off, or a named
        item. An item in the retry delay is not in it: a round with only such items rechecks, so
        it is no backlog round (#9817)."""
        return None if self.coverage is None else self.coverage.takeable


def _person_text(body: str) -> str:
    """`body` outside the job's block and refine's section: what a person wrote. Both blocks name
    the tool of an earlier check, so neither says that the item names it (#3505)."""
    outside, _ = extract_section_and_outside(
        body, CONST_ROADMAP_ALTERNATIVES_START_MARKER, CONST_ROADMAP_ALTERNATIVES_END_MARKER
    )
    return extract_section_and_outside(outside)[0]


def body_hash_of(body: str) -> str:
    """The hash of `body` outside the job's block and refine's section: what a person wrote, so a
    write of either job starts no new check."""
    return hash_text(_person_text(body))


def _recorded_time(item: Item, key: AlternativesRecordKey, name: str) -> datetime | None:
    """The time that the job record of `item` holds at `key`, or None when it holds none or the
    value is not a time."""
    recorded = item.job_record.get(key)
    if not recorded:
        return None
    try:
        return as_utc(datetime.fromisoformat(recorded))
    except ValueError:
        logger.warning(
            "The %s time recorded on #%d is not a time; the item is checked.", name, item.number
        )
        return None


def _checked_at(item: Item) -> datetime | None:
    """When the job's last check of `item` ran, or None when it recorded none or the record is
    not a time."""
    return _recorded_time(item, AlternativesRecordKey.CHECKED_AT, "check")


def _in_retry_delay(item: Item, retry_days: int, now: datetime) -> bool:
    """Whether the last check of `item` failed less than its retry delay before `now`."""
    failed_at = _recorded_time(item, AlternativesRecordKey.FAILED_AT, "failure")
    return failed_at is not None and now - failed_at < retry_delay(item, retry_days)


def _is_eligible(item: Item) -> bool:
    return (
        item.state is GitHubState.OPEN
        and item.status in {CONST_ROADMAP_STATUS_NEW, CONST_ROADMAP_STATUS_READY}
        and claimed_by(item) is None
        and is_trusted(item)
        and not item.is_tracker
        and not item.is_task
    )


def _is_due(
    item: Item, checked_at: datetime, recheck_days: int, now: datetime, adr_hash: str | None
) -> bool:
    """Whether the check of `item` made at `checked_at` is old, or its text changed since, or the
    ADRs `adr_hash` stands for differ from the ones that the check read (#4661). A skip class
    reads no ADR."""
    old = now - checked_at > timedelta(days=recheck_days)
    changed = item.job_record.get(AlternativesRecordKey.BODY_HASH) != body_hash_of(item.body)
    other_adrs = (
        adr_hash is not None
        and skip_class_of(item) is None
        and item.job_record.get(AlternativesRecordKey.ADR_HASH) != adr_hash
    )
    return old or changed or other_adrs


def _priority_settled_at(store: RoadmapStore, item: Item) -> datetime | None:
    """The time of the newest event of a Priority label of `item`, or None when the item has no
    such event. An item that is no issue of the repository now raises `GitHubNotAnIssueError`."""
    prefix = family_prefix(ItemField.PRIORITY)
    events = [
        change.at
        for change in store.label_changes(item.number)
        if change.label is not None and change.label.startswith(prefix)
    ]
    return max(events) if events else None


def _priority_settled(store: RoadmapStore, item: Item, now: datetime) -> bool:
    """Whether the last event of a Priority label of `item` is at least
    `CONST_ROADMAP_ALTERNATIVES_SETTLE_SECONDS` old, or the item has no such event. The Priority
    of a new item often drops in its first minutes, so the fast lane waits (#9817). An item that
    is no issue of the repository now is not settled: the round leaves it out (#7337)."""
    try:
        settled_at = _priority_settled_at(store, item)
    except GitHubNotAnIssueError as gone:
        gone.require_issue(item.number)
        return False
    return settled_at is None or now - settled_at >= timedelta(
        seconds=CONST_ROADMAP_ALTERNATIVES_SETTLE_SECONDS
    )


def _fast_lane(store: RoadmapStore, unchecked: Sequence[Item], now: datetime) -> list[Item]:
    """The items of the fast lane: the unchecked P0 and P1 items whose Priority settled, the
    highest priority first and then the lowest number first, at most
    `CONST_ROADMAP_ALTERNATIVES_FAST_LIMIT` of them (#9817). The reads of label events stop at
    the last item that the lane takes."""
    urgent = sorted(
        (item for item in unchecked if item.priority in CONST_ROADMAP_URGENT_PRIORITIES),
        key=lambda it: (priority_rank(it.priority), it.number),
    )
    taken: list[Item] = []
    for item in urgent:
        if len(taken) >= CONST_ROADMAP_ALTERNATIVES_FAST_LIMIT:
            break
        if _priority_settled(store, item, now):
            taken.append(item)
    return taken


def _failed_at(item: Item) -> tuple[datetime | None, bool]:
    """The failure time recorded on `item`, and whether its value is malformed."""
    recorded = item.job_record.get(AlternativesRecordKey.FAILED_AT)
    if not recorded:
        return None, False
    try:
        return as_utc(datetime.fromisoformat(recorded)), False
    except ValueError:
        logger.warning(
            "The failure time recorded on #%d is not a time; the item wakes no row.", item.number
        )
        return None, True


def _eligibility_time(
    store: RoadmapStore, item: Item, *, failure: datetime | None, retry_days: int
) -> datetime | None:
    """The later of the settle time of the newest Priority label event of `item` and the end of
    the retry delay of its failed check, or its creation time when it has neither, or None when
    it has no such time. An item that is no issue of the repository now counts as none."""
    try:
        settled_at = _priority_settled_at(store, item)
    except GitHubNotAnIssueError:
        return None
    times: list[datetime] = []
    if settled_at is not None:
        times.append(settled_at + timedelta(seconds=CONST_ROADMAP_ALTERNATIVES_SETTLE_SECONDS))
    if failure is not None:
        times.append(failure + retry_delay(item, retry_days))
    if times:
        return max(times)
    return None if item.created_at is None else as_utc(item.created_at)


def takeable_unchecked(items: Sequence[Item], *, now: datetime, retry_days: int) -> int:
    """The count of `items` that a round can take now and that hold no check, which is the queue
    that a round of the row records (`Coverage.takeable`). It reads no more than `items`
    (#11697)."""
    return sum(
        1
        for item in items
        if _is_eligible(item)
        and _checked_at(item) is None
        and not _in_retry_delay(item, retry_days, now)
    )


def fast_lane_due(
    store: RoadmapStore,
    items: Sequence[Item],
    *,
    now: datetime,
    last_success: datetime | None,
    retry_days: int,
) -> bool:
    """Whether a round gives the key `urgent_placed` to the row `alternatives` (#11199).

    The items are the open P0 and P1 items that the check can take, hold no check and are not in
    the retry delay. An item with a malformed failure time, or that is no issue of the repository
    now, counts as none. The key fires when the eligibility time of one of them is not after
    `now` and is after `last_success` (None accepts each time). The eligibility time is the later
    of the settle time of its newest Priority label event and the end of the retry delay of its
    failed check, or its creation time when it has neither. The check being off gives no key,
    before any read of label events."""
    urgent = [
        item
        for item in items
        if item.priority in CONST_ROADMAP_URGENT_PRIORITIES
        and _is_eligible(item)
        and not item.job_record.get(AlternativesRecordKey.CHECKED_AT)
    ]
    candidates: list[tuple[Item, datetime | None]] = []
    for item in urgent:
        failure, malformed = _failed_at(item)
        if malformed:
            continue
        if failure is not None and now - failure < retry_delay(item, retry_days):
            continue
        candidates.append((item, failure))
    if not candidates or not web_search_of(store).on:
        return False
    since = None if last_success is None else as_utc(last_success)
    for item, failure in candidates:
        moment = _eligibility_time(store, item, failure=failure, retry_days=retry_days)
        if moment is None:
            continue
        if moment <= now and (since is None or moment > since):
            return True
    return False


def select_items(
    store: RoadmapStore,
    *,
    item_number: int | None,
    limit: int,
    first_pass_limit: int | None = None,
    recheck_days: int,
    retry_days: int,
    now: datetime,
    adr_hash: str | None = None,
    fast: bool = False,
) -> Selection:
    """Up to `first_pass_limit` items with no check, in the order of their priority and then of
    their number, while an eligible item has no check, with no recheck in that round (#9817).
    Else up to `limit` items whose check is due, oldest check first, and the eligible
    items whose check is current. An item in the retry delay of its failed check (`retry_delay`) is in
    neither list, but the coverage counts it. `item_number` names the one open item to check, whatever its failure.
    `adr_hash` is the hash of the ADRs at HEAD, which makes due an item whose check read others.
    With `fast`, the fast lane of a new P0 or P1 item, a round takes only the unchecked P0 and P1
    items whose Priority settled, at most `CONST_ROADMAP_ALTERNATIVES_FAST_LIMIT` (#9817)."""
    if item_number is not None:
        item = store.item(item_number)
        return Selection([item] if item and item.state is GitHubState.OPEN else [], [])
    unchecked: list[Item] = []
    due: list[tuple[datetime, Item]] = []
    current: list[Item] = []
    without_check = 0
    oldest_check: datetime | None = None
    for item in filter(_is_eligible, store.items()):
        checked_at = _checked_at(item)
        if checked_at is None:
            without_check += 1
        elif oldest_check is None or checked_at < oldest_check:
            oldest_check = checked_at
        if _in_retry_delay(item, retry_days, now):
            continue
        if checked_at is None:
            unchecked.append(item)
        elif _is_due(item, checked_at, recheck_days, now, adr_hash):
            due.append((checked_at, item))
        else:
            current.append(item)
    if fast:
        ordered = _fast_lane(store, unchecked, now)
        cap = CONST_ROADMAP_ALTERNATIVES_FAST_LIMIT
    elif unchecked:
        ordered = sorted(unchecked, key=lambda it: (priority_rank(it.priority), it.number))
        cap = first_pass_limit if first_pass_limit is not None else limit
    else:
        ordered = [item for _, item in sorted(due, key=lambda pair: (pair[0], pair[1].number))]
        cap = limit
    coverage = Coverage(
        without_check, None if oldest_check is None else now - oldest_check, len(unchecked)
    )
    return Selection(ordered[:cap], current, coverage)


_JOB_FORM: Final[AlternativesJobForm] = AlternativesJobForm()


def _held_of(comments: Sequence[IssueComment | HeldComment]) -> Sequence[HeldComment]:
    if comments and isinstance(comments[0], HeldComment):
        return cast(Sequence[HeldComment], comments)
    return held_comments(cast(Sequence[IssueComment], comments))


def job_comments_fit(
    comments: Sequence[IssueComment | HeldComment], max_comment_tokens: int | None = None
) -> FittedComments:
    """The job comments of the item as the request holds them: whole, as index lines, or left out
    (#6203)."""
    job_held = [c for c in _held_of(comments) if c.job is not None and c.job != "alternatives"]
    budget = max_comment_tokens if max_comment_tokens is not None else 4096
    return fit_comments(job_held, budget, _JOB_FORM)


def alternatives_request(
    item: Item,
    comments: Sequence[IssueComment | HeldComment],
    adrs: Sequence[Adr],
    *,
    fetch: bool = False,
    max_comment_tokens: int | None = None,
    max_adr_tokens: int = CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS,
    digest: BrainDigest | None = None,
    fitted: FittedComments | None = None,
) -> str:
    """The JSON document the model reads: the item without the job's block, the replies since the
    job's last comment (every comment when it left none), the entries of the ADRs in force (#3505),
    the entries of the brain `digest` (#4682), the comments of other roadmap jobs labeled by job
    (#6203), and the budget. `comments` holds the comments of trusted authors only, so text of an
    outside account does not reach the model. The `decisions` key is left out when there is no
    ADR, and the `brain` key when the digest has no entry."""
    outside, _ = extract_section_and_outside(
        item.body, CONST_ROADMAP_ALTERNATIVES_START_MARKER, CONST_ROADMAP_ALTERNATIVES_END_MARKER
    )
    held = _held_of(comments)
    raw_comments = [c for c in comments if isinstance(c, IssueComment)]
    if raw_comments:
        trusted_raw = trusted_replies([c for c in raw_comments if not c.on_pull_request])
        after = replies_after_marker(trusted_raw, CONST_ROADMAP_ALTERNATIVES_COMMENT_MARKER)
        replies = comments_without_jobs(trusted_raw if after is None else after)[
            -CONST_ROADMAP_REFINE_MAX_REPLIES:
        ]
        person_replies = [
            truncate_to_token_limit(reply.body, max_tokens=CONST_ROADMAP_REFINE_MAX_REPLY_TOKENS)
            for reply in replies
        ]
    else:
        alt_indices = [
            idx for idx, c in enumerate(held) if CONST_ROADMAP_ALTERNATIVES_COMMENT_MARKER in c.text
        ]
        after_held = list(held[alt_indices[-1] + 1 :]) if alt_indices else list(held)
        person_replies = [
            truncate_to_token_limit(c.text, max_tokens=CONST_ROADMAP_REFINE_MAX_REPLY_TOKENS)
            for c in after_held
            if c.by_person
        ][-CONST_ROADMAP_REFINE_MAX_REPLIES:]

    if fitted is None:
        fitted = job_comments_fit(held, max_comment_tokens)

    document: dict[str, Any] = {
        "number": item.number,
        "title": item.title,
        "body": truncate_to_token_limit(
            outside.strip(), max_tokens=CONST_ROADMAP_ALTERNATIVES_MAX_BODY_TOKENS
        ),
        "replies": person_replies,
        **({"decisions": fit_to_budget(adrs, max_tokens=max_adr_tokens).text} if adrs else {}),
        **({DIGEST_KEY: digest.value()} if digest and digest.entries else {}),
        "search_budget": {
            "searches": CONST_ROADMAP_ALTERNATIVES_MAX_SEARCHES,
            "results_per_search": CONST_ROADMAP_ALTERNATIVES_SEARCH_RESULTS,
            "fact_reads": CONST_ROADMAP_ALTERNATIVES_MAX_FACT_READS,
            **({"page_fetches": CONST_ROADMAP_PAGE_FETCH_MAX} if fetch else {}),
        },
    }
    if not fitted.empty:
        document["job_comments"] = _JOB_FORM.value(fitted)

    return json.dumps(document, ensure_ascii=False, indent=REQUEST_INDENT)


_request = alternatives_request


def skip_class_of(item: Item) -> str | None:
    """The skip class of `item`: its Conventional Commit type when the type is in the closed list,
    `fix-with-stack-trace` for a `fix` whose body holds a Python traceback, else None (#2946)."""
    kind = commit_type(item.title)
    if kind in _SKIP_COMMIT_TYPES:
        return kind
    if kind == _FIX_TYPE and _STACK_TRACE_TEXT in item.body:
        return _STACK_TRACE_CLASS
    return None


def _search_missing(tools: AlternativesTools) -> str | None:
    """The retry message when the run made no search, else None."""
    return None if tools.queries else MESSAGES.roadmap.alternatives_retry_search


def _retry_message(code: str, text: str, reply: AlternativesReply, tools: AlternativesTools) -> str:
    """The message that sends `reply` back to the model once."""
    texts = MESSAGES.roadmap
    if code in ("job_verdict", "skip_only"):
        return texts.alternatives_retry_verdict.format(verdict=reply.verdict.value)
    if code == "no_search":
        return texts.alternatives_retry_search
    if code == "no_facts":
        return texts.alternatives_retry_facts.format(url=reply.tool_url)
    if code == "no_tool":
        return texts.alternatives_retry_no_tool.format(verdict=reply.verdict.value)
    if code == "url":
        unknown = _unknown_urls(reply, tools)
        if unknown:
            return texts.alternatives_retry_url.format(url=unknown[0])
    return text


def _refusal_reason(reply: AlternativesReply, tools: AlternativesTools) -> tuple[str, str] | None:
    """The stable reason code and refusal message of `reply`, or None."""
    texts = MESSAGES.roadmap
    if reply.verdict is Verdict.NOT_APPLICABLE:
        return "skip_only", texts.alternatives_reason_skip_only
    if reply.verdict in _JOB_VERDICTS:
        return "job_verdict", texts.alternatives_reason_job_verdict.format(
            verdict=reply.verdict.value
        )
    if not tools.queries:
        return "no_search", texts.alternatives_reason_no_search
    if reply.verdict in _TOOL_VERDICTS:
        if reply.tool_url is None:
            return "no_tool", texts.alternatives_reason_no_tool.format(verdict=reply.verdict.value)
        if normalize_url(reply.tool_url) not in tools.facts:
            return "no_facts", texts.alternatives_reason_no_facts.format(url=reply.tool_url)
    unknown = _unknown_urls(reply, tools)
    if unknown:
        return "url", texts.alternatives_reason_url.format(url=unknown[0])
    return None


def _unknown_urls(reply: AlternativesReply, tools: AlternativesTools) -> list[str]:
    """Each source of `reply` that no tool of the run returned, once, in the order of the reply."""
    return list(
        dict.fromkeys(url for url in reply.sources if normalize_url(url) not in tools.allowed_urls)
    )


def _refusal(reply: AlternativesReply, tools: AlternativesTools) -> str | None:
    """Why the job refuses `reply`, or None."""
    reason = _refusal_reason(reply, tools)
    return reason[1] if reason is not None else None


def _checked_tool(
    reply: AlternativesReply, tools: AlternativesTools, now: datetime
) -> CheckedTool | None:
    """The tool of a tool verdict, from the facts read; None for any other verdict."""
    if reply.verdict not in _TOOL_VERDICTS or reply.tool_url is None:
        return None
    return _checked(tools.facts[normalize_url(reply.tool_url)], now)


def _checked(facts: ToolFacts, now: datetime) -> CheckedTool:
    """`facts` as the job writes them: the model wrote none of them."""
    return CheckedTool(
        name=facts.name,
        url=facts.url,
        license=facts.license,
        last_activity=facts.last_activity,
        maintained=facts.maintained(now),
        project=facts.project or project_of(facts.url),
    )


def _clean(texts: Sequence[str], allowed_urls: set[str]) -> tuple[str, ...]:
    """The model's `texts` on one line each, with no live link, mention, image, tag or marker."""
    return tuple(sanitize_text(" ".join(text.split()), allowed_urls) for text in texts)


def _tool_line(tool: CheckedTool, tool_name: str | None = None) -> str:
    """The tool on one line of the block, with its URL, license, last activity and maintained
    state."""
    texts = MESSAGES.roadmap
    return texts.alternatives_block_tool.format(
        name=tool_name or tool.name,
        url=tool.url,
        license=tool.license or texts.alternatives_not_stated,
        date=_day(tool.last_activity),
        maintained=(
            texts.alternatives_maintained if tool.maintained else texts.alternatives_not_maintained
        ),
    )


def _basis(check: Check) -> list[str]:
    """The line that says why the job gave the verdict `rejected` or `in-use`, or none."""
    texts = MESSAGES.roadmap
    if check.verdict is Verdict.REJECTED and check.adr is not None:
        return [texts.alternatives_basis_rejected.format(number=check.adr)]
    if check.verdict is Verdict.IN_USE and check.in_repository:
        return [texts.alternatives_basis_in_repository]
    if check.verdict is Verdict.IN_USE:
        return [texts.alternatives_basis_in_use]
    return []


def _considered_section(tools: Sequence[CheckedTool]) -> list[str]:
    """The tools whose facts a tool read, each with its license and its last activity (#2944)."""
    texts = MESSAGES.roadmap
    return _list_section(
        texts.alternatives_comment_considered,
        [
            texts.alternatives_comment_considered_tool.format(
                name=tool.name,
                url=tool.url,
                license=tool.license or texts.alternatives_not_stated,
                date=_day(tool.last_activity),
            )
            for tool in tools
        ],
    )


def _search_section(searches: Sequence[Search]) -> list[str]:
    """The answered searches, each with its result count (#2944, #4044)."""
    texts = MESSAGES.roadmap
    return _list_section(
        texts.alternatives_comment_queries,
        [
            texts.alternatives_comment_search.format(query=search.query, results=search.results)
            for search in searches
        ],
    )


def _folded_section(check: Check) -> list[str]:
    """The tools considered, the searches and the sources in one block that GitHub shows closed,
    so the comment shows the verdict and its evidence first (#6168); none when all three are
    empty."""
    texts = MESSAGES.roadmap
    # A source that the block lists as a link of the reference step is in the block, not here
    # (#6193). `check.references` holds the links of the block in each mode of the step.
    in_block = {
        link.url for link in (*check.references.permalinks, *check.references.documentation)
    }
    lists = [
        _considered_section(check.considered),
        _search_section(check.searches),
        _list_section(
            texts.alternatives_comment_sources,
            [source for source in check.sources if source not in in_block],
        ),
    ]
    shown = [section for section in lists if section]
    if not shown:
        return []
    inside = "\n\n".join("\n".join(section) for section in shown)
    return [
        texts.alternatives_comment_fold_open.format(count=len(check.searches)),
        "",
        inside,
        "",
        texts.alternatives_comment_fold_close,
    ]


def _list_section(title: str, lines: Sequence[str]) -> list[str]:
    item = MESSAGES.roadmap.alternatives_comment_item
    return [title, *(item.format(text=line) for line in lines)] if lines else []


def _result_before(check: Check) -> str:
    """The result that the job record of the item held before `check`: its verdict and its tool,
    or no check."""
    texts = MESSAGES.roadmap
    record = check.item.job_record
    verdict = record.get(AlternativesRecordKey.VERDICT)
    if not verdict:
        return texts.alternatives_comment_before_none
    tool = record.get(AlternativesRecordKey.TOOL)
    if tool:
        return texts.alternatives_comment_before_tool.format(verdict=verdict, tool=tool)
    return texts.alternatives_comment_before_no_tool.format(verdict=verdict)


def _reference_sections(references: References) -> list[list[str]]:
    """The links of the reference step, as the block lists them: the permalinks of the reference
    implementations, then the official documentation (#4672). No link gives no section."""
    texts = MESSAGES.roadmap
    return [
        _list_section(
            texts.alternatives_block_references, [link.url for link in references.permalinks]
        ),
        _list_section(
            texts.alternatives_block_documentation, [link.url for link in references.documentation]
        ),
    ]


def _comment_of(check: Check) -> str:
    """The comment of a check, the event of a change of its result: the marker, the line that says
    the result in the block of the body changed and what it was before, and the folded evidence of
    the run. The result and the links of the reference step (#4672) are in the block only (#6195,
    #6193). A skip class has no evidence, so it gets no comment: the text is empty."""
    if check.skip_class:
        return ""
    texts = MESSAGES.roadmap
    sections = [
        [
            CONST_ROADMAP_ALTERNATIVES_COMMENT_MARKER,
            texts.alternatives_comment_changed.format(before=_result_before(check)),
        ],
        _folded_section(check),
    ]
    return "\n\n".join("\n".join(section) for section in sections if section)


def _block_of(check: Check) -> str:
    """The block of the body, between the job's two markers: the current result of the check. Its
    first lines give the date and the verdict, the skip class, the basis of a verdict of the job,
    the tool and the reason of the model; then what the tool covers and what it lacks (#6195), and
    the links of the reference step (#4672). A code fence or an HTML block that its text leaves
    open gets its close before the end marker, so the end marker stays an HTML block of its own
    (#6627)."""
    texts = MESSAGES.roadmap
    detail = (
        texts.alternatives_block_no_tool
        if check.tool is None
        else _tool_line(check.tool, check.tool_name)
    )
    skip = (
        [texts.alternatives_block_skip_class.format(skip_class=check.skip_class)]
        if check.skip_class
        else []
    )
    reason = [texts.alternatives_block_reason.format(reason=check.reason)] if check.reason else []
    conflict = (
        [
            texts.alternatives_block_adr_conflict.format(
                adr=check.adr_conflict.adr,
                option=check.adr_conflict.option,
            )
        ]
        if check.adr_conflict is not None
        else []
    )
    head = [
        texts.alternatives_block_verdict.format(
            date=check.checked_at.date().isoformat(), verdict=check.verdict.value
        ),
        *skip,
        *_basis(check),
        detail,
        *conflict,
        *reason,
    ]
    lacks_section = (
        [texts.alternatives_block_lacks_unverified]
        if check.lacks_unverified and not check.lacks
        else _list_section(texts.alternatives_block_lacks, check.lacks)
    )
    sections = [
        head,
        _list_section(texts.alternatives_block_covers, check.covers),
        lacks_section,
        *_reference_sections(check.references),
    ]
    inside = close_open_block("\n\n".join("\n".join(section) for section in sections if section))
    return "\n".join(
        [CONST_ROADMAP_ALTERNATIVES_START_MARKER, inside, CONST_ROADMAP_ALTERNATIVES_END_MARKER]
    )


def _marker_problem(body: str) -> str | None:
    """Why the job writes no block to `body`, or None: it holds a marker of the block that bounds
    a block (`block_marker_spans`) with no partner, so a write could replace a person's text
    between the two. A marker that a person quotes in a code span, a code block or a paragraph is
    the person's text, and the block goes at the end (#6627). In a block that a person leaves open
    to the end of the body, only the job blocks at its end bound a block, so a lone marker line in
    it is a quote too (#6736)."""
    markers = (CONST_ROADMAP_ALTERNATIVES_START_MARKER, CONST_ROADMAP_ALTERNATIVES_END_MARKER)
    if job_block_bounds(body, *markers) is None and block_marker_spans(body, markers):
        return MESSAGES.roadmap.alternatives_reason_markers
    return None


def _with_block(body: str, block: str) -> str:
    """`body` with its block of the job replaced by `block`, or with `block` at its end when no
    pair of HTML-block markers delimits one (#6627). A code fence or an HTML block that the body
    leaves open at its end gets its close before `block`, so the markers of `block` stay HTML blocks
    of their own. A block that a person leaves open above a job block gets its close before that
    job block first (`close_blocks_before_markers`), so the old block is replaced in place and each
    other job block stays readable (#6736)."""
    body = close_blocks_before_markers(body)
    bounds = job_block_bounds(
        body, CONST_ROADMAP_ALTERNATIVES_START_MARKER, CONST_ROADMAP_ALTERNATIVES_END_MARKER
    )
    if bounds is None:
        return f"{close_open_block(body.rstrip())}\n\n{block}" if body.strip() else block
    start, end = bounds
    return f"{body[:start]}{block}{body[end:]}"


def _completed(partial: Check) -> Check:
    """`partial` with the new body and the comment that its fields give."""
    return replace(
        partial,
        new_body=_with_block(partial.item.body, _block_of(partial)),
        comment=_comment_of(partial),
    )


def _skip_check(item: Item, skip_class: str, now: datetime) -> Check | CheckFailure:
    """The check of a skip-class item: `not-applicable` with its class, and no tool and no web
    search; or the failure when the body holds an unpaired marker."""
    problem = _marker_problem(item.body)
    if problem is not None:
        return CheckFailure(
            item, problem, CONST_ROADMAP_ALTERNATIVES_REFUSED_ERROR, now, reason_code="marker"
        )
    return _completed(
        Check(
            item=item,
            verdict=Verdict.NOT_APPLICABLE,
            tool=None,
            covers=(),
            lacks=(),
            searches=(),
            sources=(),
            checked_at=now,
            body_hash=body_hash_of(item.body),
            new_body="",
            comment="",
            skip_class=skip_class,
        )
    )


def adr_hash_of(adrs: Sequence[Adr]) -> str:
    """The hash of the entries of `adrs`, the ADRs that the model reads (#4661)."""
    return hash_text("\n\n".join(adr.entry for adr in adrs))


def _confirmed_adr(number: int, tool_names: tuple[str, ...], adrs: Sequence[Adr]) -> bool:
    """Whether `adrs`, the ADRs in force that the model saw, hold ADR `number` and it rejects the
    tool: only its rejected options name the tool (#4661)."""
    adr = next((candidate for candidate in adrs if candidate.number == number), None)
    return adr is not None and rejects(adr, *tool_names)


def _same_repository(
    item: Item, tool: CheckedTool, reply: AlternativesReply, repo: str | None
) -> bool:
    """Whether `tool` is the repository that holds `item` (#6441)."""
    own_project = f"github.com/{repo.lower()}" if repo else project_of(item.url)
    if own_project is None:
        return False
    tool_project = tool.project or project_of(tool.url)
    if tool_project is not None and tool_project == own_project:
        return True
    own_slug = own_project.removeprefix("github.com/")
    return (reply.tool_name or "").strip().casefold() == own_slug


def _verdict_of(
    item: Item,
    reply: AlternativesReply,
    tool: CheckedTool | None,
    adrs: Sequence[Adr],
    inventory: Inventory | None,
    *,
    repo: str | None = None,
) -> tuple[Verdict, int | None, bool]:
    """The verdict of the check, the ADR that rejected its tool (#3505), and whether the
    repository uses the tool (#4661, #6441). The item's own repository gives `in-use` first.
    Then a confirmed rejected-subject ADR gives `rejected` (even when in the inventory, such as
    ADR 0061 bubblewrap). Then the inventory gives `in-use`, then `in_use` from the item text."""
    if tool is None:
        return reply.verdict, None, False
    if _same_repository(item, tool, reply, repo):
        return Verdict.IN_USE, None, True
    tool_names = (tool.name, reply.tool_name or "")
    if reply.adr is not None:
        if _confirmed_adr(reply.adr, tool_names, adrs):
            return Verdict.REJECTED, reply.adr, False
        logger.info(
            "The alternatives check of #%d dropped ADR %d: no ADR in force holds that number and "
            "rejects the tool.",
            item.number,
            reply.adr,
        )
    if inventory is not None and inventory.uses(tool.url, tool.project):
        return Verdict.IN_USE, None, True
    if reply.verdict in _TOOL_VERDICTS and item_names_tool(
        item.title, item.body, tool.url, tool.name, reply.tool_name or ""
    ):
        return Verdict.IN_USE, None, False
    if reply.in_use:
        logger.info(
            "The alternatives check of #%d dropped the flag in_use: the item does not name the "
            "tool.",
            item.number,
        )
    return reply.verdict, None, False


def _has_fetched_source(reply: AlternativesReply, tools: AlternativesTools) -> bool:
    """Whether at least one URL in `reply.sources` is a page that the run fetched (#8043)."""
    if tools.pages is None or not tools.pages.fetched:
        return False
    fetched = {normalize_url(url) for url in tools.pages.fetched}
    return any(normalize_url(url) in fetched for url in reply.sources)


def _confirmed_adr_conflict(
    item: Item,
    reply: AlternativesReply,
    adrs: Sequence[Adr],
    *,
    mode: RowMode,
) -> AdrConflict | None:
    """Confirm `reply.adr_conflict` against `adrs` and person text, dropping unconfirmed ones (#5514)."""
    proposal = reply.adr_conflict
    if proposal is None or mode == "off" or not adrs:
        return None
    confirmed = confirm_adr_conflict(
        proposal.adr,
        proposal.option,
        proposal.quote,
        adrs,
        title=item.title,
        body=item.body,
    )
    if confirmed is None:
        logger.info(
            "The alternatives check of #%d dropped unconfirmed ADR %04d conflict (%s).",
            item.number,
            proposal.adr,
            proposal.option,
        )
        return None
    adr_num, option_text, quote_text = confirmed
    return AdrConflict(adr=adr_num, option=option_text, quote=quote_text)


def ask_conflict_asked(
    item: Item, reply: AlternativesReply, adrs: Sequence[Adr], *, mode: RowMode
) -> None:
    """Ask the decision point `alternatives.adr_conflict_asked` whether the item asks for the
    rejected option of the conflict that `reply` proposes and the job confirms (#10605). The point
    runs in shadow: the answer writes its decision record and its count, and the conflict is
    recorded for each band. Only a process with the model key calls it: the `agent` phase, or a
    check that runs in one process (ADR 0061)."""
    chain = conflict_asked_of(load_settings())
    conflict = _confirmed_adr_conflict(item, reply, adrs, mode=mode) if chain else None
    if chain is None or conflict is None:
        return
    adr = next(candidate for candidate in adrs if candidate.number == conflict.adr)
    chain.decide(
        ConflictCase(
            adr_title=adr.title,
            option=conflict.option,
            options_text=adr.options,
            quote=conflict.quote,
            need=item.title,
        ),
        subject=f"#{item.number}",
    )


def validate_reply(
    item: Item,
    reply: AlternativesReply,
    tools: AlternativesTools,
    now: datetime,
    adrs: Sequence[Adr],
    *,
    inventory: Inventory | None = None,
    returns: int = 0,
    chain: ResolverChain[Mapping[str, Any]] | None = None,
    band: Band | None = None,
    repo: str | None = None,
    brain_used: tuple[str, ...] = (),
    adr_conflicts_mode: RowMode = DEFAULT_ROADMAP_ALTERNATIVES_ADR_CONFLICTS,
) -> Check | CheckFailure:
    """The check that `reply` makes, or the failure when the job refuses it. `adrs` are the ADRs
    in force that the model saw, which confirm the ADR that the reply names. `inventory` holds the
    tools that the repository uses (#4661); a read of deps.dev that it makes can raise
    `httpx2.HTTPError` or `ValidationError`. `brain_used` names the brain entries that the digest
    of the request used (#4682)."""
    searches = len(tools.searches)
    refusal = _refusal_reason(reply, tools)
    if refusal is not None:
        code, text = refusal
        if code == "url":
            for url in _unknown_urls(reply, tools):
                logger.warning(
                    "The alternatives check of #%d refused its reply (url): the reply cites %s, "
                    "and no tool of the run returned it.",
                    item.number,
                    url,
                )
        if band is None and chain is not None:
            earlier_code = item.job_record.get(AlternativesRecordKey.FAILED_REASON)
            record = chain.decide(
                {"code": code, "earlier_code": earlier_code}, subject=f"#{item.number}"
            )
            band = record.band
        return CheckFailure(
            item,
            text,
            CONST_ROADMAP_ALTERNATIVES_REFUSED_ERROR,
            now,
            reason_code=code,
            band=band,
            searches=searches,
            returns=returns,
        )
    problem = _marker_problem(item.body)
    if problem is not None:
        return CheckFailure(
            item,
            problem,
            CONST_ROADMAP_ALTERNATIVES_REFUSED_ERROR,
            now,
            reason_code="marker",
            searches=searches,
            returns=returns,
        )
    allowed = tools.allowed_urls
    tool = _checked_tool(reply, tools, now)
    verdict, adr, in_repository = _verdict_of(item, reply, tool, adrs, inventory, repo=repo)
    unverified_lacks = bool(
        reply.lacks and reply.verdict in _TOOL_VERDICTS and not _has_fetched_source(reply, tools)
    )
    adr_conflict = _confirmed_adr_conflict(item, reply, adrs, mode=adr_conflicts_mode)
    return _completed(
        Check(
            item=item,
            verdict=verdict,
            adr=adr,
            adr_hash=adr_hash_of(adrs),
            in_repository=in_repository,
            tool=tool,
            covers=_clean(reply.covers, allowed),
            lacks=() if unverified_lacks else _clean(reply.lacks, allowed),
            searches=tuple(
                Search(_clean([search.query], allowed)[0], search.results)
                for search in tools.searches
            ),
            considered=tuple(_checked(facts, now) for facts in tools.facts.values()),
            reason=_clean([reply.reason], allowed)[0],
            sources=tuple(dict.fromkeys(normalize_url(url) for url in reply.sources)),
            checked_at=now,
            body_hash=body_hash_of(item.body),
            new_body="",
            comment="",
            returns=returns,
            band=band,
            reference_queries=tuple(
                reply.reference_queries[:CONST_ROADMAP_ALTERNATIVES_REFERENCE_MAX_CODE_SEARCHES]
            ),
            # The reference step requests a page as the search gave its URL: a host answers the
            # page of a directory with its last slash only.
            reference_sources=tuple(
                dict.fromkeys(
                    tools.given_urls.get(normalize_url(url), url) for url in reply.sources
                )
            ),
            brain_used=brain_used,
            tool_name=(reply.tool_name or "").strip() or None,
            lacks_unverified=unverified_lacks,
            adr_conflict=adr_conflict,
        )
    )


def _stopped_reason(stopped: InvestigationStopped) -> str:
    """The reason of a run that stopped: the class of the error and, when it has one, its masked
    message (#2562, #2922)."""
    texts = MESSAGES.roadmap
    if not stopped.message:
        return texts.alternatives_reason_stopped.format(reason=stopped.reason)
    return texts.alternatives_reason_stopped_message.format(
        reason=stopped.reason, message=stopped.message
    )


def _stopped_code(stopped: InvestigationStopped) -> str:
    """The stable reason code of an investigation that stopped."""
    if stopped.schema_broken:
        return "schema_broken"
    if stopped.output_limit:
        return "output_limit"
    if stopped.invalid_arguments:
        return "invalid_arguments"
    if stopped.reason == "UsageLimitExceeded":
        return "timeout"
    return stopped.reason.lower()


class _OutputChecker:
    """Evaluates an investigation answer against refusal rules and decision chain."""

    def __init__(
        self,
        tools: AlternativesTools,
        chain: ResolverChain[Mapping[str, Any]] | None,
        item_number: int,
        earlier_code: str | None,
    ) -> None:
        self.tools = tools
        self.chain = chain
        self.item_number = item_number
        self.earlier_code = earlier_code
        self.last_band: Band | None = None
        self.returns = 0

    def check(self, answer: AlternativesReply) -> str | None:
        refusal = _refusal_reason(answer, self.tools)
        if refusal is None:
            return None
        code, text = refusal
        band: Band | None = None
        if self.chain is not None:
            record = self.chain.decide(
                {"code": code, "earlier_code": self.earlier_code}, subject=f"#{self.item_number}"
            )
            band = record.band
        self.last_band = band

        if self.returns > 0:
            return None
        if self.chain is not None and self.chain.mode is Mode.ON:
            if band is Band.REVIEW:
                self.returns += 1
                return _retry_message(code, text, answer, self.tools)
            return None
        # The codes of the cuts table are the only codes of the one return in the modes rule,
        # shadow and off. `no_tool` and `url` stay in the table after #10786 also when a 7-day
        # count of refused runs is 0: `_refusal_reason` yields both from a reply, and the checker
        # sends each back once with a message of its own.
        if code in load_fixable_codes():
            self.returns += 1
            return _retry_message(code, text, answer, self.tools)
        return None


def _stopped_failure(
    item: Item,
    reply: InvestigationStopped,
    now: datetime,
    chain: ResolverChain[Mapping[str, Any]] | None,
    earlier_code: str | None,
    *,
    searches: int,
    returns: int,
) -> CheckFailure:
    logger.warning(
        "The alternatives check of #%d was skipped: its run stopped (%s).",
        item.number,
        reply.reason,
    )
    code = _stopped_code(reply)
    band = None
    if chain is not None:
        record = chain.decide(
            {"code": code, "earlier_code": earlier_code}, subject=f"#{item.number}"
        )
        band = record.band
    return CheckFailure(
        item,
        _stopped_reason(reply),
        reply.reason,
        now,
        reason_code=code,
        band=band,
        searches=searches,
        returns=returns,
    )


def _with_references(
    store: RoadmapStore,
    check: Check,
    step: ReferenceStep,
    inventory: Inventory | None,
    repo: str,
) -> Check:
    """`check` after the reference step of its item (#4672). The step reads the body outside the
    block of the job, the queries of the model reply and the sources of the check. The check
    writes the links of the step only in mode `on`, and only when the step ran to its end or
    found a link. A step that failed says nothing about the item, and mode `plan` and mode `off`
    write nothing: the check then shows the links that the job record holds, so the block and the
    record stay as they are."""
    text, _ = extract_section_and_outside(
        check.item.body,
        CONST_ROADMAP_ALTERNATIVES_START_MARKER,
        CONST_ROADMAP_ALTERNATIVES_END_MARKER,
    )
    found = step.run(
        store,
        ReferenceRequest(
            number=check.item.number,
            title=check.item.title,
            text=text,
            repo=repo,
            now=check.checked_at,
            model_queries=check.reference_queries,
            sources=check.reference_sources,
            inventory=inventory,
        ),
    )
    writes = step.mode == "on" and (found.complete or bool(found.links))
    recorded = check.item.job_record.get(AlternativesRecordKey.REFS)
    return _completed(
        replace(
            check,
            references=found if writes else recorded_references(recorded),
            writes_references=writes,
            references_found=len(found.links),
        )
    )


def _check_one(
    store: RoadmapStore,
    item: Item,
    *,
    model: Any,
    prompt: str,
    adrs: Sequence[Adr],
    inventory: Inventory | None,
    now: datetime,
    fetch: bool,
    chain: ResolverChain[Mapping[str, Any]] | None = None,
    repo: str | None = None,
    references: ReferenceStep | None = None,
    brain: BrainIndex | None = None,
    adr_conflicts_mode: RowMode = DEFAULT_ROADMAP_ALTERNATIVES_ADR_CONFLICTS,
) -> Check | CheckFailure:
    """One item's check, and then the reference step of the item when the run has one (#4672). A
    failed check runs no reference step. `brain` is the brain index that the check reads its
    digest from, none when the run reads no brain (#4682)."""
    outcome = _verdict_check(
        store,
        item,
        model=model,
        prompt=prompt,
        adrs=adrs,
        inventory=inventory,
        now=now,
        fetch=fetch,
        chain=chain,
        repo=repo,
        brain=brain,
        adr_conflicts_mode=adr_conflicts_mode,
    )
    if isinstance(outcome, CheckFailure) or references is None or repo is None:
        return outcome
    return _with_references(store, outcome, references, inventory, repo)


def _verdict_check(
    store: RoadmapStore,
    item: Item,
    *,
    model: Any,
    prompt: str,
    adrs: Sequence[Adr],
    inventory: Inventory | None,
    now: datetime,
    fetch: bool,
    chain: ResolverChain[Mapping[str, Any]] | None = None,
    repo: str | None = None,
    brain: BrainIndex | None = None,
    adr_conflicts_mode: RowMode = DEFAULT_ROADMAP_ALTERNATIVES_ADR_CONFLICTS,
) -> Check | CheckFailure:
    """One item's check: the skip check of a skip class, else its agent run, with the brain digest
    of the item from `brain` in its request (#4682), and its validated reply. A failed read of
    deps.dev skips the item (#4661). Raises `AICredentialsError` when the model refuses the key."""
    skip_class = skip_class_of(item)
    if skip_class is not None:
        return _skip_check(item, skip_class, now)
    comments = trusted_replies(store.comments_on(item.number))
    pages = (
        PageFetch(
            TOOLSET_ALTERNATIVES,
            named=named_urls(item.title, item.body),
            comment_urls=named_urls(*(comment.body for comment in comments)),
        )
        if fetch
        else None
    )
    fitted = job_comments_fit(held_comments(comments))
    tools = AlternativesTools(
        store=store,
        pages=pages,
        adrs=adrs,
        research=research_ask(pages, TOOLSET_ALTERNATIVES),
    )
    digest = read_digest(brain, item.number, adrs)
    if brain is not None:
        emit(
            BRAIN_FIRST_READS_TOTAL,
            1,
            {"row": RoadmapJob.ALTERNATIVES.value, "result": digest.first_read.value},
        )
    request = alternatives_request(item, comments, adrs, fetch=fetch, digest=digest, fitted=fitted)
    texts = MESSAGES.roadmap
    if chain is None:
        chain = chain_of(REPLY_FIXABLE, load_settings())
    earlier_code = item.job_record.get(AlternativesRecordKey.FAILED_REASON)
    checker = _OutputChecker(tools, chain, item.number, earlier_code)

    from devops_cli.roadmap.agent_run import RunTrace, tool_counts_by_run

    trace = RunTrace(row="alternatives", run_index=1)
    try:
        reply = investigate(
            model,
            prompt,
            request,
            tools,
            AlternativesReply,
            output_check=checker.check,
            window=task_window("alternatives"),
            trace=trace,
            row="alternatives",
            toolset=TOOLSET_ALTERNATIVES,
            record_metrics=True,
            name="alternatives_check",
        )
    except AICredentialsError:
        raise
    except AIClientError as exc:
        logger.warning(
            "The alternatives check of #%d was skipped: its model call failed (%s).",
            item.number,
            type(exc).__name__,
        )
        error = type(exc).__name__
        reason = texts.alternatives_reason_error.format(error=error)
        return CheckFailure(
            item,
            reason,
            error,
            now,
            failure_class_of(exc),
            searches=len(tools.searches),
            returns=checker.returns,
            tool_calls=tuple(
                (run_idx, tuple(sorted(counts.items())))
                for run_idx, counts in sorted(tool_counts_by_run([trace]).items())
            ),
        )
    tool_tuples = tuple(
        (run_idx, tuple(sorted(counts.items())))
        for run_idx, counts in sorted(tool_counts_by_run([trace]).items())
    )
    if isinstance(reply, InvestigationStopped):
        return replace(
            _stopped_failure(
                item,
                reply,
                now,
                chain,
                earlier_code,
                searches=len(tools.searches),
                returns=checker.returns,
            ),
            tool_calls=tool_tuples,
        )
    ask_conflict_asked(item, reply, adrs, mode=adr_conflicts_mode)
    try:
        return replace(
            validate_reply(
                item,
                reply,
                tools,
                now,
                adrs,
                inventory=inventory,
                returns=checker.returns,
                chain=chain,
                band=checker.last_band,
                repo=repo,
                brain_used=digest.used,
                adr_conflicts_mode=adr_conflicts_mode,
            ),
            tool_calls=tool_tuples,
        )
    except (httpx2.HTTPError, ValidationError) as exc:
        logger.warning(
            "The alternatives check of #%d was skipped: its read of the tools in use failed (%s).",
            item.number,
            type(exc).__name__,
        )
        error = type(exc).__name__
        return CheckFailure(
            item,
            texts.alternatives_reason_inventory.format(error=error),
            error,
            now,
            searches=len(tools.searches),
            returns=checker.returns,
            tool_calls=tool_tuples,
        )


def _settled(
    store: RoadmapStore, item: Item, writer: AlternativesWriter | None, **reads: Any
) -> Check | CheckFailure | None:
    """The result of the check of `item`, which `writer` wrote when the run has one, or None for
    an item that is no issue of the repository now. A read or a write of the round then raised
    `GitHubNotAnIssueError` for its number, and the store dropped its record and logged it. The
    round leaves that item out: it has no check and no failure, and the next round does not
    select it (#7337)."""
    try:
        with attempt_context():
            outcome = _check_one(store, item, **reads)
            if writer is not None:
                writer.settle(outcome)
    except GitHubNotAnIssueError as gone:
        if gone.number != item.number:
            raise
        return None
    return outcome


# ── Entry points ──────────────────────────────────────────────────────────────


def plan_alternatives(
    store: RoadmapStore,
    *,
    repo: str,
    item_number: int | None = None,
    job_item: int | None = None,
    limit: int | None = None,
    now: datetime | None = None,
    investigator: Any = None,
    writer: AlternativesWriter | None = None,
    source: Path | None = None,
    reference_step: ReferenceStep | None = None,
    item_traces: bool = False,
    fast: bool = False,
) -> AlternativesPlan:
    """Plans the checks of the selected items. It writes nothing unless the caller gives a
    `writer`: the writer then gets the result of each item as soon as that item is checked, so a
    kill of the worker loses at most the check in progress (#4034). An item that is no issue of
    the repository now is left out, and the round goes on with the next item (#7337). With
    `item_traces`, each item runs in a `service.item alternatives` span, the root of a trace of
    its own (#9476). A run of the command line starts no item span, so the trace of the command
    holds the work of each item. `limit` replaces both `roadmap.alternatives.limit` and
    `roadmap.alternatives.first_pass_limit`. With `job_item`, the run calls `select_items` with
    the round limits and `item_number=None`, checks only `job_item` when that selection returns
    it, and makes a temporary depth-1 shallow clone at HEAD when `source` is None to read
    deployed inventory paths (#4573). With `fast`, the round is the fast lane of the new P0 and
    P1 items (`select_items`, #9817). `investigator` is the pydantic-ai model of the runs, the
    `alternatives` task's by default. `source` is a clone of the repository at HEAD, whose
    deployed paths name the tools in use (#4661); with none and no `job_item`, the run reads the
    SBOM only. `reference_step` is the reference step of the run (#4672), the one that
    `roadmap.alternatives.references` and the settings give by default. The checks read their
    brain digest from the brain index of `repo`, unless `roadmap.brain.digest` is `off` (#4682)."""
    moment = now or datetime.now(UTC)
    web = web_search_of(store)
    if not web.on:
        return AlternativesPlan(repo=repo, off_reason=web.off_reason)
    settings = load_settings()
    config = settings.roadmap.alternatives
    # Every ADR in force stays part of the check: the newest entries go into `decisions` in full
    # up to the cap, older ones appear as index lines for `read_adr`, and the hash and
    # confirmation cover all records in force (#8544).
    adrs = read_adrs(store)
    selection = select_items(
        store,
        item_number=None if job_item is not None else item_number,
        limit=config.limit if limit is None else limit,
        first_pass_limit=config.first_pass_limit if limit is None else None,
        recheck_days=config.recheck_days,
        retry_days=config.retry_days,
        now=moment,
        adr_hash=adr_hash_of(adrs),
        fast=fast and item_number is None and job_item is None and limit is None,
    )
    selected = (
        [it for it in selection.selected if it.number == job_item]
        if job_item is not None
        else list(selection.selected)
    )
    if not selected:
        return AlternativesPlan(repo=repo, current=selection.current, coverage=selection.coverage)
    model = investigator or get_task_model("alternatives")
    needs_inventory = any(skip_class_of(it) is None for it in selected)
    brain = digest_index(repo, settings)
    checks: list[Check] = []
    failures: list[CheckFailure] = []
    with ExitStack() as opened:
        effective_source = source
        if needs_inventory and effective_source is None and job_item is not None:
            import tempfile

            from devops_cli.config.constants import CONST_GITHUB_CLONE_URL
            from devops_cli.git.operations import clone_repo

            folder = Path(
                opened.enter_context(tempfile.TemporaryDirectory(prefix="roadmap-alternatives-"))
            )
            clone_repo(CONST_GITHUB_CLONE_URL.format(repo=repo), folder, depth=1)
            effective_source = folder
        # A skip-class item makes no model call and names no tool, so it needs no inventory.
        inventory = (
            read_inventory(store, effective_source, config.inventory_paths)
            if needs_inventory
            else None
        )
        prompt = alternatives_prompt(package_systems_of(inventory, effective_source))
        # The check is on for a public repository only, so the step of the run is not private.
        references = reference_step or opened.enter_context(
            open_reference_step(
                store,
                mode=config.references,
                private=False,
                optional=configured_optional_providers(settings),
                relevance=relevance_of(settings),
            )
        )
        for item in selected:
            with item_span("alternatives", repo, item.number, own_trace=item_traces) as span:
                outcome = _settled(
                    store,
                    item,
                    writer,
                    model=model,
                    prompt=prompt,
                    adrs=adrs,
                    inventory=inventory,
                    now=moment,
                    fetch=web.fetch,
                    repo=repo,
                    references=references,
                    brain=brain,
                    adr_conflicts_mode=config.adr_conflicts,
                )
                end_item_span(
                    span,
                    outcome.error_class if isinstance(outcome, CheckFailure) else None,
                )
            if isinstance(outcome, CheckFailure):
                failures.append(outcome)
            elif outcome is not None:
                checks.append(outcome)
    return AlternativesPlan(
        repo=repo,
        checks=checks,
        failures=failures,
        current=selection.current,
        coverage=selection.coverage,
    )


def record_coverage(plan: AlternativesPlan) -> None:
    """Sends the two coverage gauges of `plan` for its repository: the eligible items with no
    check, and the age of the oldest check. The age is left out while no item has a check. A plan
    with no coverage, a named item or a check that is off, sends nothing (#2950)."""
    coverage = plan.coverage
    if coverage is None:
        return
    attributes = {"repo": plan.repo}
    emit(ROADMAP_ALTERNATIVES_UNCHECKED_ITEMS, coverage.unchecked, attributes)
    if coverage.oldest_age is not None:
        emit(ROADMAP_ALTERNATIVES_OLDEST_CHECK_AGE, coverage.oldest_age.total_seconds(), attributes)


def _unchanged_since_read(store: RoadmapStore, check: Check) -> bool:
    """Whether issue `check.item` still holds the text the check read, so a person's edit since
    is not written over."""
    if body_hash_of(store.read_issue_body(check.item.number)) == check.body_hash:
        return True
    logger.warning(
        "Skipping #%d: the body changed between the read and the write.", check.item.number
    )
    return False


def _result_changed(check: Check) -> bool:
    """Whether `check` is the first check of its item, or gives another verdict or another tool than
    the record of the earlier check (#4054). A tool and no tool are different results."""
    record = check.item.job_record
    recorded_verdict = record.get(AlternativesRecordKey.VERDICT)
    if not recorded_verdict:
        return True
    tool = check.tool.url if check.tool else None
    return recorded_verdict != check.verdict.value or record.get(AlternativesRecordKey.TOOL) != tool


def _brain_used_mark(check: Check) -> dict[str, str | None]:
    """The mark `alternatives.brain_used` of the write of `check`: the ids of the brain entries
    that its digest used, with a space between them (#4682). A check whose digest used none clears
    the key, and writes none when the record holds none."""
    if check.brain_used or AlternativesRecordKey.BRAIN_USED in check.item.job_record:
        return {AlternativesRecordKey.BRAIN_USED: " ".join(check.brain_used) or None}
    return {}


def _posts_comment(check: Check) -> bool:
    """Whether the write of `check` posts its comment: the check of an item that is no skip class,
    whose result changed (#4054, #6195)."""
    return check.skip_class is None and _result_changed(check)


class AlternativesWriter:
    """The writes of one alternatives round, made when each item is checked (#4034).

    `plan_alternatives` gives it the result of each item. A kill of the worker then loses at most
    the check in progress, and a write that a rate limit refuses ends the round with the checks
    that are written. A check whose body a person changed since the read is left for the next
    run.
    """

    def __init__(self, store: RoadmapStore, repo: str) -> None:
        self._store = store
        self._repo = repo
        self.written = 0

    def settle(self, outcome: Check | CheckFailure) -> None:
        """Write the result of one item. The block and the marks are written for every check. The
        comment is posted only for a first check and for a check whose verdict or tool differs from
        the record (#4054), and never for a skip class (#6195). A check is counted in
        `devops_cli_roadmap_alternatives_total` by its verdict, and its searches in
        `devops_cli_roadmap_alternatives_searches` (#2950). A failure is recorded in the job record
        of its item: the time and the class of the error. Each written check and each failure logs
        one result line for the repository (#4845); a check whose body a person changed since the
        read logs none, as the next run checks the item again. The recorded body hash is the hash
        of the body that the check writes, so the close of an open block that the write adds
        before the block is no change on the next run (#6627). A check that writes the links of
        the reference step puts them in `alternatives.refs`, clears the key when the step found
        none, and adds 1 to `devops_cli_brain_references_total` with the result `linked` for each
        link. Any other check leaves the key as it is (#4672). The same write records the brain
        entries that the digest of the check used (`_brain_used_mark`, #4682)."""
        from devops_cli.roadmap.checkout import (
            CheckoutJob,
            check_out_with_attempt,
            write_check_in_end,
        )

        number = outcome.item.number
        if isinstance(outcome, CheckFailure):
            unit, attempt = check_out_with_attempt(
                self._store, number, CheckoutJob.ALTERNATIVES, repo=self._repo, item=outcome.item
            )
            write_check_in_end(
                self._store,
                outcome.item,
                CheckoutJob.ALTERNATIVES,
                unit=unit,
                result="failed",
                marks=failure_marks(outcome),
            )
            self._log(outcome, attempt=attempt)
            return
        if not _unchanged_since_read(self._store, outcome):
            return
        unit, attempt = check_out_with_attempt(
            self._store, number, CheckoutJob.ALTERNATIVES, repo=self._repo, item=outcome.item
        )
        posts = _posts_comment(outcome)
        marks: dict[str, str | None] = {
            AlternativesRecordKey.CHECKED_AT: outcome.checked_at.isoformat(),
            AlternativesRecordKey.BODY_HASH: body_hash_of(outcome.new_body),
            AlternativesRecordKey.VERDICT: outcome.verdict.value,
            AlternativesRecordKey.TOOL: outcome.tool.url if outcome.tool else None,
            AlternativesRecordKey.TOOL_ID: outcome.tool.canonical_id if outcome.tool else None,
            AlternativesRecordKey.ADR_HASH: outcome.adr_hash,
            AlternativesRecordKey.FAILED_AT: None,
            AlternativesRecordKey.FAILED_ERROR: None,
            **cleared_class_marks(outcome.item),
        }
        if AlternativesRecordKey.FAILED_REASON in outcome.item.job_record:
            marks[AlternativesRecordKey.FAILED_REASON] = None
        if outcome.tool_name or AlternativesRecordKey.TOOL_NAME in outcome.item.job_record:
            marks[AlternativesRecordKey.TOOL_NAME] = outcome.tool_name
        if outcome.adr_conflict is not None:
            marks[AlternativesRecordKey.ADR_CONFLICT] = json.dumps(
                {
                    "adr": f"{outcome.adr_conflict.adr:04d}",
                    "option": outcome.adr_conflict.option,
                    "quote": outcome.adr_conflict.quote,
                },
                sort_keys=True,
            )
        elif AlternativesRecordKey.ADR_CONFLICT in outcome.item.job_record:
            marks[AlternativesRecordKey.ADR_CONFLICT] = None
        links = outcome.references.links if outcome.writes_references else ()
        recorded = AlternativesRecordKey.REFS in outcome.item.job_record
        if outcome.writes_references and (links or recorded):
            marks[AlternativesRecordKey.REFS] = " ".join(link.url for link in links) or None
        marks |= _brain_used_mark(outcome)
        write_check_in_end(
            self._store,
            outcome.item,
            CheckoutJob.ALTERNATIVES,
            unit=unit,
            result=outcome.verdict.value,
            marks=marks,
            body=outcome.new_body,
        )
        if posts:
            self._store.job_comment(
                CommentTarget.issue(number),
                JobComment(
                    job=CommentJob.ALTERNATIVES,
                    key=f"alternatives-{number}",
                    kind=CommentKind.EVENT,
                    body=outcome.comment,
                    facts={
                        "verdict": outcome.verdict.value,
                        "tool": outcome.tool.url if outcome.tool else "",
                        "body_hash": body_hash_of(outcome.new_body),
                    },
                ),
            )
        for link in links:
            count(link.provider, Result.LINKED)
        emit(ROADMAP_ALTERNATIVES_TOTAL, 1, {"verdict": outcome.verdict.value})
        emit(
            ROADMAP_ALTERNATIVES_SEARCHES,
            len(outcome.searches),
            {"verdict": outcome.verdict.value},
        )
        self.written += 1
        self._log(outcome, attempt=attempt)

    def _log(self, outcome: Check | CheckFailure, *, attempt: int | None = None) -> None:
        """Log the result line of one item: the verdict of a check, or `refused` for a reply that
        the job refused and `failed` for another failure, with the code of the error as the
        reason. The reason of a check is its skip class, or `none`. `searches` counts the searches
        that a provider answered and `returns` the replies sent back to the model, for a failure
        too (#6346). `references` counts the links that the reference step verified (#4672)."""
        from devops_cli.roadmap.checkout import attempt_count

        names: dict[str, str] = {}
        if isinstance(outcome, CheckFailure):
            result = "refused" if _refused_failure(outcome) else "failed"
            failure, searches, reason, returns = (
                outcome.failure_class,
                outcome.searches,
                outcome.reason_code or outcome.error_class,
                outcome.returns,
            )
            references = 0
        else:
            result, failure = outcome.verdict.value, None
            searches, reason, returns = (
                len(outcome.searches),
                outcome.skip_class or "none",
                outcome.returns,
            )
            references = outcome.references_found
        if outcome.band is not None:
            names["band"] = outcome.band.value
        names["reason"] = reason
        if isinstance(outcome, Check) and outcome.adr_conflict is not None:
            names["adr_conflict"] = f"{outcome.adr_conflict.adr:04d}"
        tool_map = {run_idx: dict(pairs) for run_idx, pairs in outcome.tool_calls} or None
        counts = {
            **attempt_count(attempt),
            "searches": searches,
            "returns": returns,
            "references": references,
        }
        log_job_result(
            RoadmapJob.ALTERNATIVES,
            self._repo,
            outcome.item.number,
            result,
            failure=failure,
            counts=counts,
            names=names,
            tool_counts_by_run=tool_map,
        )


def failure_marks(failure: CheckFailure) -> dict[str, str | None]:
    """The marks that a failed check writes in the job record of its item."""
    return {
        AlternativesRecordKey.FAILED_AT: failure.failed_at.isoformat(),
        AlternativesRecordKey.FAILED_ERROR: failure.error_class,
        AlternativesRecordKey.FAILED_REASON: failure.reason_code,
        **failure_class_marks(failure.item, failure.failure_class),
    }


def next_try(item: Item, *, retry_days: int, now: datetime) -> datetime | None:
    """The time from which a round takes `item` again when the delay of its failed check holds it
    `now`, or None when no delay holds it or no round takes such an item."""
    until = retry_at(item, retry_days)
    return until if until is not None and now < until and _is_eligible(item) else None


def _refused_failure(failure: CheckFailure) -> bool:
    """Whether the result line of `failure` holds `result=refused` (#10714)."""
    return (
        failure.error_class == CONST_ROADMAP_ALTERNATIVES_REFUSED_ERROR
        or failure.reason_code is not None
    )


def _infra_cut(failure: CheckFailure) -> bool:
    """Whether the result line of `failure` holds `infra=true` (#10714)."""
    return failure.failure_class in INFRA_CLASSES


def raise_for_failed_checks(plan: AlternativesPlan) -> None:
    """Fail a run that tried items and checked none, once the failures are recorded (#2949). A run
    that checked at least one item, or tried none, does not fail. A run whose failures are all
    refused results with no infrastructure cut does not fail: the result line and the job record
    keep each failure (#10714). The error names each skipped item with its reason, and holds no
    text of the model."""
    if plan.checks or not plan.failures:
        return
    if all(_refused_failure(failure) and not _infra_cut(failure) for failure in plan.failures):
        return
    texts = MESSAGES.roadmap
    items = ", ".join(
        texts.alternatives_failed_item.format(number=failure.item.number, reason=failure.reason)
        for failure in plan.failures
    )
    raise RoadmapAlternativesError(
        texts.alternatives_failed.format(count=len(plan.failures), items=items),
        failed_items=[failure.item.number for failure in plan.failures],
    )


def dry_run_alternatives(
    repo: str, *, item: int | None = None, limit: int | None = None
) -> AlternativesPlan:
    """The plan a dry run returns, having made no external request."""
    from devops_cli.roadmap.request_plan import alternatives_requests

    reads, writes = alternatives_requests(repo, item=item, limit=limit)
    return AlternativesPlan(repo=repo, dry_run=True, requests=reads, write_requests=writes)


def render_alternatives_plan(plan: AlternativesPlan) -> str:
    """The report: each check, each item whose check is current, and each skipped item."""
    texts = MESSAGES.roadmap
    lines = [texts.alternatives_title.format(repo=plan.repo)]
    if plan.off_reason:
        lines.append(texts.alternatives_off.format(reason=plan.off_reason))
        return "\n".join(lines)
    if not (plan.checks or plan.current or plan.failures):
        lines.append(texts.alternatives_none)
        return "\n".join(lines)
    if plan.checks:
        lines.append(texts.alternatives_checked_heading)
        lines += [
            texts.alternatives_check_line.format(
                number=check.item.number, title=check.item.title, verdict=check.verdict.value
            )
            for check in plan.checks
        ]
    if plan.current:
        lines.append(texts.alternatives_current_heading)
        lines += [
            texts.alternatives_current_line.format(
                number=item.number,
                title=item.title,
                date=_day(_checked_at(item)),
            )
            for item in plan.current
        ]
    if plan.failures:
        lines.append(texts.alternatives_skipped_heading)
        lines += [
            texts.alternatives_skipped_line.format(
                number=failure.item.number, title=failure.item.title, reason=failure.reason
            )
            for failure in plan.failures
        ]
    return "\n".join(lines)


__all__ = [
    "AdrConflict",
    "AlternativesPlan",
    "AlternativesReply",
    "AlternativesTools",
    "AlternativesWriter",
    "Check",
    "CheckFailure",
    "CheckedTool",
    "Coverage",
    "Search",
    "Selection",
    "ToolFacts",
    "Verdict",
    "adr_hash_of",
    "alternatives_prompt",
    "alternatives_request",
    "ask_conflict_asked",
    "body_hash_of",
    "dry_run_alternatives",
    "failure_marks",
    "fast_lane_due",
    "item_names_tool",
    "next_try",
    "package_systems_of",
    "plan_alternatives",
    "raise_for_failed_checks",
    "record_coverage",
    "render_alternatives_plan",
    "select_items",
    "skip_class_of",
    "takeable_unchecked",
    "validate_reply",
]
