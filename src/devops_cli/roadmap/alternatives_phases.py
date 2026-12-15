"""The alternatives unit on the phases `prepare`, `agent` and `publish` (#5506, ADR 0061).

Each phase runs in its own container of `roadmap-alternatives` and exchanges files under `--work`:

- `prepare` (App key, no AI key) reads the item, ADRs, inventory, brain digest, and comments with
  the token of `ServiceRow.ALTERNATIVES`, writes `state/state.json` (private to `prepare` and
  `publish`) and, when the model must decide, `work/input.json` (in the shared `emptyDir`).
- `agent` (AI key only, no App key, no GitHub token, no `state/` mount) refuses to start when its
  environment holds any GitHub credential, reads `work/input.json`, runs the investigation with no
  GitHub store or request, and writes its typed `AlternativesReply` result to `out/result.json`
  and `out/summary.json`.
- `publish` (App key, `--work` and `--work/state` mounted read-only) reads `state/state.json` and
  `out/result.json` as data (`read_run_file`), validates the result against `AlternativesReply`,
  hydrates public GitHub repository facts if needed, builds typed write proposals for the item,
  and applies only declared kinds targeting the item within per-kind caps.
"""

from __future__ import annotations

import json
import logging
import tempfile
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Final, Literal
from urllib.parse import urlparse

import httpx2
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from devops_cli.ai.client.factory import get_task_model
from devops_cli.ai.client.models import AIClientError, AICredentialsError
from devops_cli.ai.web_search import normalize_url
from devops_cli.config.constants import (
    CONST_GITHUB_CLONE_URL,
    CONST_ROADMAP_PHASE_INPUT_FILE,
    CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    CONST_ROADMAP_PHASE_STATE_FILE,
    CONST_ROADMAP_PHASE_SUMMARY_FILE,
    CONST_ROADMAP_REFINE_TOOL_MAX_CHARS,
)
from devops_cli.config.defaults import DEFAULT_ROADMAP_ALTERNATIVES_ADR_CONFLICTS, RowMode
from devops_cli.config.settings import load_settings
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.exceptions.roadmap import PhaseOutputError, RoadmapAlternativesError
from devops_cli.git.operations import clone_repo
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.adr import Adr, AdrFrontMatter, read_adrs
from devops_cli.roadmap.agent_run import RunTrace, tool_counts_by_run
from devops_cli.roadmap.alternatives import (
    AlternativesPlan,
    AlternativesReply,
    AlternativesTools,
    AlternativesWriter,
    Check,
    CheckFailure,
    Search,
    ToolFacts,
    _brain_used_mark,
    _OutputChecker,
    _posts_comment,
    _skip_check,
    _stopped_failure,
    _unchanged_since_read,
    _with_references,
    adr_hash_of,
    alternatives_prompt,
    alternatives_request,
    body_hash_of,
    comments_indexed,
    job_comments_fit,
    package_systems_of,
    select_items,
    skip_class_of,
    validate_reply,
)
from devops_cli.roadmap.alternatives_reply_fixable import REPLY_FIXABLE
from devops_cli.roadmap.ask_tools import research_ask
from devops_cli.roadmap.brain_digest import digest_index, read_digest
from devops_cli.roadmap.checkout import CheckoutJob, check_out, write_check_in_end
from devops_cli.roadmap.decision_point import chain_of
from devops_cli.roadmap.decision_step import Band
from devops_cli.roadmap.failure import FailureClass, failure_class_of
from devops_cli.roadmap.inventory import Inventory, project_of, read_inventory
from devops_cli.roadmap.item_comments import CommentReader, HeldComment, held_comments
from devops_cli.roadmap.job_result import RoadmapJob, attempt_context
from devops_cli.roadmap.page_fetch import TOOLSET_ALTERNATIVES, PageFetch, named_urls
from devops_cli.roadmap.phases.files import AgentSummary, RunFolders, read_run_file, write_json
from devops_cli.roadmap.phases.guard import require_agent_no_github_credentials
from devops_cli.roadmap.references.mcp_provider import configured_optional_providers
from devops_cli.roadmap.references.providers import Result, count
from devops_cli.roadmap.references.relevance import relevance_of
from devops_cli.roadmap.references.step import ReferenceStep, open_reference_step
from devops_cli.roadmap.refine.refine import web_search_of
from devops_cli.roadmap.refine.refine_investigation import (
    InvestigationStopped,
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
    JobComment,
    RoadmapStore,
)
from devops_cli.roadmap.trust import trusted_replies
from devops_cli.telemetry.instruments import (
    BRAIN_FIRST_READS_TOTAL,
    ROADMAP_ALTERNATIVES_SEARCHES,
    ROADMAP_ALTERNATIVES_TOTAL,
    emit,
)

logger = logging.getLogger(__name__)

# The agent output file written under `out/` and read as data by `publish`.
ALTERNATIVES_RESULT_FILE: Final[str] = "result.json"


class AlternativesWriteKind(StrEnum):
    """The declared GitHub write kinds of the alternatives publish phase (#5506)."""

    UPDATE_BODY = "update_body"
    COMMENT = "comment"
    RECORD_FAILURE = "record_failure"


DEFAULT_ALTERNATIVES_WRITE_CAPS: Final[dict[str, int]] = {
    AlternativesWriteKind.UPDATE_BODY.value: 1,
    AlternativesWriteKind.COMMENT.value: 1,
    AlternativesWriteKind.RECORD_FAILURE.value: 1,
}

DECLARED_ALTERNATIVES_WRITE_KINDS: Final[frozenset[str]] = frozenset(
    kind.value for kind in AlternativesWriteKind
)


class _PhaseModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class WriteProposal(_PhaseModel):
    """One typed write proposal evaluated by `CappedAlternativesPublisher` (#5506)."""

    kind: str
    item: int
    payload: dict[str, Any] = Field(default_factory=dict)


@dataclass(frozen=True)
class PublishOutcome:
    """The applied and refused write proposals of one publish run (#5506)."""

    applied: tuple[WriteProposal, ...] = ()
    refused: tuple[tuple[WriteProposal, str], ...] = ()


class CappedAlternativesPublisher:
    """Safe-outputs publisher for the alternatives unit (#5506, ADR 0061).

    Applies only proposals whose `item` matches `expected_item`, whose `kind` is declared for the
    alternatives job, and whose per-kind count has not reached the cap for this run. Refuses all
    other proposals without writing to GitHub and logs one line per capped kind naming `kind`,
    `cap`, and `count`.
    """

    def __init__(
        self,
        store: RoadmapStore,
        repo: str,
        *,
        expected_item: int,
        caps: Mapping[str, int] | None = None,
        declared_kinds: frozenset[str] = DECLARED_ALTERNATIVES_WRITE_KINDS,
    ) -> None:
        self._store = store
        self._repo = repo
        self._expected_item = expected_item
        self._caps: dict[str, int] = dict(DEFAULT_ALTERNATIVES_WRITE_CAPS)
        if caps is not None:
            self._caps.update(caps)
        self._declared = declared_kinds

    def publish_proposals(
        self,
        proposals: Sequence[WriteProposal],
        *,
        item_obj: Item | None = None,
    ) -> PublishOutcome:
        """Apply eligible proposals within per-kind caps and refuse the rest."""
        applied: list[WriteProposal] = []
        refused: list[tuple[WriteProposal, str]] = []
        seen_by_kind: dict[str, int] = {}
        applied_by_kind: dict[str, int] = {}
        capped_kinds: set[str] = set()

        for proposal in proposals:
            if proposal.item != self._expected_item:
                logger.warning(
                    "Alternatives publish refused cross-item write: expected=#%d got=#%d kind=%s",
                    self._expected_item,
                    proposal.item,
                    proposal.kind,
                )
                refused.append((proposal, "wrong_item"))
                continue
            if proposal.kind not in self._declared:
                logger.warning(
                    "Alternatives publish refused undeclared write kind: item=#%d kind=%s",
                    proposal.item,
                    proposal.kind,
                )
                refused.append((proposal, "undeclared_kind"))
                continue
            seen_by_kind[proposal.kind] = seen_by_kind.get(proposal.kind, 0) + 1
            cap = self._caps.get(proposal.kind, 0)
            already = applied_by_kind.get(proposal.kind, 0)
            if already >= cap:
                capped_kinds.add(proposal.kind)
                refused.append((proposal, "cap_exceeded"))
                continue
            self._apply_one(proposal, item_obj=item_obj)
            applied_by_kind[proposal.kind] = already + 1
            applied.append(proposal)

        for kind in sorted(capped_kinds):
            logger.warning(
                "Alternatives publish capped writes: kind=%s cap=%d count=%d",
                kind,
                self._caps.get(kind, 0),
                seen_by_kind[kind],
            )
        return PublishOutcome(applied=tuple(applied), refused=tuple(refused))

    def _apply_one(self, proposal: WriteProposal, *, item_obj: Item | None) -> None:
        if proposal.kind == AlternativesWriteKind.COMMENT.value:
            self._store.job_comment(
                CommentTarget.issue(proposal.item),
                JobComment(
                    job=CommentJob.ALTERNATIVES,
                    key=str(proposal.payload.get("key") or f"alternatives-{proposal.item}"),
                    kind=CommentKind.EVENT,
                    body=str(proposal.payload.get("body") or ""),
                    facts=dict(proposal.payload.get("facts") or {}),
                ),
            )
            return
        target_item = item_obj or self._store.item(proposal.item)
        if target_item is None:
            raise PhaseOutputError(f"Item #{proposal.item} not found during alternatives publish.")
        unit = check_out(
            self._store,
            proposal.item,
            CheckoutJob.ALTERNATIVES,
            repo=self._repo,
            item=target_item,
        )
        if proposal.kind == AlternativesWriteKind.RECORD_FAILURE.value:
            write_check_in_end(
                self._store,
                target_item,
                CheckoutJob.ALTERNATIVES,
                unit=unit,
                result="failed",
                marks=dict(proposal.payload.get("marks") or {}),
            )
            return
        if proposal.kind == AlternativesWriteKind.UPDATE_BODY.value:
            write_check_in_end(
                self._store,
                target_item,
                CheckoutJob.ALTERNATIVES,
                unit=unit,
                result=str(proposal.payload.get("result") or "none"),
                marks=dict(proposal.payload.get("marks") or {}),
                body=str(proposal.payload.get("body") or ""),
            )


class SerializedAdr(_PhaseModel):
    """Serializable ADR entry carried between `prepare`, `agent`, and `publish`."""

    number: int
    title: str
    options: str
    front_matter: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_adr(cls, adr: Adr) -> SerializedAdr:
        return cls(
            number=adr.number,
            title=adr.title,
            options=adr.options,
            front_matter=adr.front_matter.model_dump(mode="json", by_alias=True),
        )

    def to_adr(self) -> Adr:
        return Adr(
            number=self.number,
            title=self.title,
            options=self.options,
            front_matter=AdrFrontMatter.model_validate(self.front_matter),
        )


class SerializedComment(_PhaseModel):
    """Serializable trusted issue comment carried into the agent input."""

    id: int | None = None
    author_login: str | None = None
    body: str
    created_at: str
    author_association: str | None = None

    @classmethod
    def from_comment(cls, comment: IssueComment) -> SerializedComment:
        return cls(
            id=comment.id,
            author_login=comment.author_login,
            body=comment.body,
            created_at=comment.created_at.isoformat(),
            author_association=comment.author_association,
        )

    def to_comment(self) -> IssueComment:
        return IssueComment(
            id=self.id,
            author_login=self.author_login,
            body=self.body,
            created_at=datetime.fromisoformat(self.created_at),
            author_association=self.author_association,
        )


class SerializedItem(_PhaseModel):
    """Serializable snapshot of an item held in `state/state.json`."""

    number: int
    title: str
    url: str
    body: str
    state: str = GitHubState.OPEN.value
    status: str | None = None
    priority: str | None = None
    value: str | None = None
    effort: str | None = None
    owner: str | None = None
    labels: tuple[str, ...] = ()
    updated_at: str | None = None
    author_association: str = "NONE"
    job_record: dict[str, str] = Field(default_factory=dict)

    @classmethod
    def from_item(cls, item: Item) -> SerializedItem:
        return cls(
            number=item.number,
            title=item.title,
            url=item.url,
            body=item.body,
            state=item.state.value,
            status=item.status,
            priority=item.priority,
            value=item.value,
            effort=item.effort,
            owner=item.owner,
            labels=tuple(item.labels),
            updated_at=item.updated_at.isoformat() if item.updated_at else None,
            author_association=item.author_association,
            job_record={str(k): str(v) for k, v in item.job_record.items() if v is not None},
        )

    def to_item(self) -> Item:
        return Item(
            number=self.number,
            title=self.title,
            url=self.url,
            body=self.body,
            state=GitHubState(self.state),
            status=self.status,
            priority=self.priority,
            value=self.value,
            effort=self.effort,
            owner=self.owner,
            labels=self.labels,
            updated_at=datetime.fromisoformat(self.updated_at) if self.updated_at else None,
            author_association=self.author_association,
            job_record=dict(self.job_record),
        )


class SerializedInventory(_PhaseModel):
    """Serializable `Inventory` snapshot written to `state/state.json`.

    Stores extracted installed packages and deployed repository slugs rather than raw deployed
    file text so `state/state.json` stays under `CONST_ROADMAP_PHASE_JSON_MAX_BYTES` (#10060).
    """

    packages: tuple[str, ...] = ()
    deployed: str = ""
    suffixes: tuple[str, ...] = ()
    tools: tuple[str, ...] = ()
    installed: tuple[str, ...] = ()
    slugs: tuple[str, ...] = ()

    @classmethod
    def from_inventory(cls, inventory: Inventory) -> SerializedInventory:
        return cls(
            packages=tuple(sorted(inventory.packages)),
            suffixes=tuple(sorted(inventory.suffixes)),
            tools=tuple(sorted(inventory.tools)),
            installed=tuple(sorted(inventory.installed_packages)),
            slugs=tuple(sorted(inventory.deployed_slugs)),
        )

    def to_inventory(self) -> Inventory:
        return Inventory(
            packages=frozenset(self.packages),
            deployed=self.deployed,
            suffixes=frozenset(self.suffixes),
            tools=frozenset(self.tools),
            installed=frozenset(self.installed),
            slugs=frozenset(self.slugs),
        )


class SerializedSearch(_PhaseModel):
    query: str
    results: int


class SerializedToolFacts(_PhaseModel):
    name: str
    url: str
    license: str | None = None
    last_activity: str | None = None
    archived: bool = False
    project: str | None = None

    @classmethod
    def from_facts(cls, facts: ToolFacts) -> SerializedToolFacts:
        return cls(
            name=facts.name,
            url=facts.url,
            license=facts.license,
            last_activity=facts.last_activity.isoformat() if facts.last_activity else None,
            archived=facts.archived,
            project=facts.project,
        )

    def to_facts(self) -> ToolFacts:
        return ToolFacts(
            name=self.name,
            url=self.url,
            license=self.license,
            last_activity=datetime.fromisoformat(self.last_activity)
            if self.last_activity
            else None,
            archived=self.archived,
            project=self.project,
        )


class AlternativesState(_PhaseModel):
    """`state/state.json`, written by `prepare` and read read-only by `publish`."""

    repo: str
    item: int
    checked_at: str
    selected: bool = False
    off_reason: str = ""
    skip_class: str | None = None
    item_data: SerializedItem | None = None
    adrs: tuple[SerializedAdr, ...] = ()
    inventory: SerializedInventory | None = None
    brain_used: tuple[str, ...] = ()
    adr_conflicts_mode: str = DEFAULT_ROADMAP_ALTERNATIVES_ADR_CONFLICTS
    references_mode: str = "off"


class AlternativesInput(_PhaseModel):
    """`work/input.json`, written by `prepare` in the shared `emptyDir` and read by `agent`."""

    repo: str
    item: int
    title: str
    body: str
    prompt: str
    request: str
    fetch: bool = False
    adrs: tuple[SerializedAdr, ...] = ()
    comments: tuple[SerializedComment, ...] = ()
    comments_indexed: bool = False
    earlier_code: str | None = None


class AlternativesAgentResult(_PhaseModel):
    """`out/result.json`, written by `agent` and validated strictly by `publish`."""

    status: Literal["ok", "stopped", "failed"]
    reply: AlternativesReply | None = None
    searches: tuple[SerializedSearch, ...] = ()
    facts: tuple[SerializedToolFacts, ...] = ()
    allowed_urls: tuple[str, ...] = ()
    given_urls: dict[str, str] = Field(default_factory=dict)
    fetched_urls: tuple[str, ...] = ()
    returns: int = 0
    tool_calls: tuple[tuple[int, tuple[tuple[str, int], ...]], ...] = ()
    error: str = ""
    error_class: str = ""
    reason: str = ""
    reason_code: str | None = None
    failure_class: str | None = None
    band: str | None = None


@dataclass(frozen=True)
class AlternativesPhaseReport:
    """Summary returned by `prepare_alternatives` and `agent_alternatives`."""

    phase: str
    repo: str
    item: int
    status: str

    def to_json(self) -> str:
        return json.dumps(
            {
                "job": "alternatives",
                "phase": self.phase,
                "repo": self.repo,
                "item": self.item,
                "result": self.status,
                "written": False,
            }
        )


def prepare_alternatives(
    store: RoadmapStore,
    *,
    repo: str,
    item_number: int,
    work_dir: Path,
    source: Path | None = None,
    job_item: bool = False,
    now: datetime | None = None,
) -> AlternativesPhaseReport:
    """Prepare phase: read GitHub item, ADRs, inventory, comments, and brain digest, then write
    `state/state.json` and (when a model call is required) `work/input.json` (#5506)."""
    moment = now or datetime.now(UTC)
    folders = RunFolders(work_dir).make()
    web = web_search_of(store)
    if not web.on:
        write_json(
            folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
            AlternativesState(
                repo=repo,
                item=item_number,
                checked_at=moment.isoformat(),
                selected=False,
                off_reason=web.off_reason or "off",
            ),
        )
        return AlternativesPhaseReport("prepare", repo, item_number, "off")

    settings = load_settings()
    config = settings.roadmap.alternatives
    adrs = read_adrs(store)
    selection = select_items(
        store,
        item_number=None if job_item else item_number,
        limit=config.limit,
        first_pass_limit=config.first_pass_limit,
        recheck_days=config.recheck_days,
        retry_days=config.retry_days,
        now=moment,
        adr_hash=adr_hash_of(adrs),
    )
    matched = [it for it in selection.selected if it.number == item_number]
    if not matched:
        write_json(
            folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
            AlternativesState(
                repo=repo,
                item=item_number,
                checked_at=moment.isoformat(),
                selected=False,
            ),
        )
        return AlternativesPhaseReport("prepare", repo, item_number, "not_selected")

    item = matched[0]
    skip_class = skip_class_of(item)
    serialized_adrs = tuple(SerializedAdr.from_adr(adr) for adr in adrs)
    if skip_class is not None:
        write_json(
            folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
            AlternativesState(
                repo=repo,
                item=item.number,
                checked_at=moment.isoformat(),
                selected=True,
                skip_class=skip_class,
                item_data=SerializedItem.from_item(item),
                adrs=serialized_adrs,
                adr_conflicts_mode=config.adr_conflicts,
                references_mode=config.references,
            ),
        )
        return AlternativesPhaseReport("prepare", repo, item.number, "skip_class")

    brain = digest_index(repo, settings)
    digest = read_digest(brain, item.number, adrs)
    if brain is not None:
        emit(
            BRAIN_FIRST_READS_TOTAL,
            1,
            {"row": RoadmapJob.ALTERNATIVES.value, "result": digest.first_read.value},
        )
    with ExitStack() as opened:
        effective_source = source
        if effective_source is None:
            folder = Path(
                opened.enter_context(tempfile.TemporaryDirectory(prefix="roadmap-alternatives-"))
            )
            clone_repo(CONST_GITHUB_CLONE_URL.format(repo=repo), folder, depth=1)
            effective_source = folder
        inventory = read_inventory(store, effective_source, config.inventory_paths)
        prompt = alternatives_prompt(package_systems_of(inventory, effective_source))

    comments = trusted_replies(store.comments_on(item.number))
    held = held_comments(comments)
    fitted = job_comments_fit(held)
    request = alternatives_request(
        item, comments, adrs, fetch=web.fetch, digest=digest, fitted=fitted
    )

    write_json(
        folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
        AlternativesState(
            repo=repo,
            item=item.number,
            checked_at=moment.isoformat(),
            selected=True,
            item_data=SerializedItem.from_item(item),
            adrs=serialized_adrs,
            inventory=SerializedInventory.from_inventory(inventory),
            brain_used=tuple(digest.used),
            adr_conflicts_mode=config.adr_conflicts,
            references_mode=config.references,
        ),
    )
    write_json(
        folders.work / CONST_ROADMAP_PHASE_INPUT_FILE,
        AlternativesInput(
            repo=repo,
            item=item.number,
            title=item.title,
            body=item.body,
            prompt=prompt,
            request=request,
            fetch=web.fetch,
            adrs=serialized_adrs,
            comments=tuple(SerializedComment.from_comment(c) for c in comments),
            comments_indexed=comments_indexed(fitted),
            earlier_code=item.job_record.get(AlternativesRecordKey.FAILED_REASON),
        ),
    )
    return AlternativesPhaseReport("prepare", repo, item.number, "prepared")


def agent_alternatives(
    *,
    work_dir: Path,
    investigator: Any = None,
    now: datetime | None = None,
) -> AlternativesPhaseReport:
    """Agent phase: verify no GitHub credential is present, read `work/input.json`, run the
    investigation with no GitHub store, and write `out/result.json` + `out/summary.json` (#5506)."""
    require_agent_no_github_credentials(error_cls=RoadmapAlternativesError)
    moment = now or datetime.now(UTC)
    folders = RunFolders(work_dir)
    input_path = folders.work / CONST_ROADMAP_PHASE_INPUT_FILE
    if not input_path.exists():
        return AlternativesPhaseReport("agent", "", 0, "skipped")

    raw_input = read_run_file(
        folders,
        folders.work,
        CONST_ROADMAP_PHASE_INPUT_FILE,
        limit=CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    )
    try:
        agent_input = AlternativesInput.model_validate_json(raw_input)
    except ValidationError as exc:
        raise PhaseOutputError(f"Invalid alternatives input file: {exc}") from exc

    adrs = tuple(entry.to_adr() for entry in agent_input.adrs)
    comments = [entry.to_comment() for entry in agent_input.comments]
    pages = (
        PageFetch(
            TOOLSET_ALTERNATIVES,
            named=named_urls(agent_input.title, agent_input.body),
            comment_urls=named_urls(*(comment.body for comment in comments)),
        )
        if agent_input.fetch
        else None
    )
    held: tuple[HeldComment, ...] = held_comments(comments)
    reader = CommentReader(held, max_chars=CONST_ROADMAP_REFINE_TOOL_MAX_CHARS)
    tools = AlternativesTools(
        store=None,
        pages=pages,
        comments=reader,
        adrs=adrs,
        research=research_ask(pages, TOOLSET_ALTERNATIVES),
        comments_indexed=agent_input.comments_indexed,
    )
    chain = chain_of(REPLY_FIXABLE, load_settings())
    checker = _OutputChecker(tools, chain, agent_input.item, agent_input.earlier_code)
    model = investigator or get_task_model("alternatives")
    trace = RunTrace(row="alternatives", run_index=1)

    result: AlternativesAgentResult
    try:
        reply = investigate(
            model,
            agent_input.prompt,
            agent_input.request,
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
        error = type(exc).__name__
        tool_tuples = tuple(
            (run_idx, tuple(sorted(counts.items())))
            for run_idx, counts in sorted(tool_counts_by_run([trace]).items())
        )
        result = AlternativesAgentResult(
            status="failed",
            searches=tuple(
                SerializedSearch(query=s.query, results=s.results) for s in tools.searches
            ),
            returns=checker.returns,
            tool_calls=tool_tuples,
            error=error,
            error_class=error,
            reason=MESSAGES.roadmap.alternatives_reason_error.format(error=error),
            failure_class=failure_class_of(exc).value,
        )
    else:
        tool_tuples = tuple(
            (run_idx, tuple(sorted(counts.items())))
            for run_idx, counts in sorted(tool_counts_by_run([trace]).items())
        )
        if isinstance(reply, InvestigationStopped):
            fake_item = Item(
                number=agent_input.item,
                title=agent_input.title,
                url="",
                body=agent_input.body,
            )
            stopped = _stopped_failure(
                fake_item,
                reply,
                moment,
                chain,
                agent_input.earlier_code,
                searches=len(tools.searches),
                returns=checker.returns,
            )
            result = AlternativesAgentResult(
                status="stopped",
                searches=tuple(
                    SerializedSearch(query=s.query, results=s.results) for s in tools.searches
                ),
                returns=checker.returns,
                tool_calls=tool_tuples,
                error=stopped.error_class,
                error_class=stopped.error_class,
                reason=stopped.reason,
                reason_code=stopped.reason_code,
                band=stopped.band.value if stopped.band is not None else None,
            )
        else:
            result = AlternativesAgentResult(
                status="ok",
                reply=reply,
                searches=tuple(
                    SerializedSearch(query=s.query, results=s.results) for s in tools.searches
                ),
                facts=tuple(SerializedToolFacts.from_facts(fact) for fact in tools.facts.values()),
                allowed_urls=tuple(sorted(tools.allowed_urls)),
                given_urls=dict(tools.given_urls),
                fetched_urls=tuple(sorted(pages.fetched)) if pages is not None else (),
                returns=checker.returns,
                tool_calls=tool_tuples,
                band=(
                    checker.last_band.value
                    if checker.returns == 0 and checker.last_band is not None
                    else None
                ),
            )

    out_dir = folders.make_out()
    write_json(out_dir / ALTERNATIVES_RESULT_FILE, result)
    write_json(
        out_dir / CONST_ROADMAP_PHASE_SUMMARY_FILE,
        AgentSummary(counts={"searches": len(result.searches), "returns": result.returns}),
    )
    return AlternativesPhaseReport("agent", agent_input.repo, agent_input.item, result.status)


def _hydrate_github_facts(
    store: RoadmapStore,
    reply: AlternativesReply,
    tools: AlternativesTools,
) -> None:
    """When the agent returned a `github.com/<owner>/<repo>` URL and made no GitHub requests,
    hydrate `ToolFacts` in `publish` (which holds the App key) before `validate_reply`."""
    if not reply.tool_url:
        return
    normalized = normalize_url(reply.tool_url)
    if normalized in tools.facts:
        return
    parsed = urlparse(normalized)
    if parsed.hostname != "github.com":
        return
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 2:
        return
    slug = f"{parts[0]}/{parts[1]}"
    try:
        repo_facts = store.repository_facts(slug)
    except GitHubOperationError:
        return
    if repo_facts is None:
        return
    url = normalize_url(repo_facts.url)
    tools.facts[url] = ToolFacts(
        name=repo_facts.full_name,
        url=url,
        license=repo_facts.license,
        last_activity=repo_facts.pushed_at,
        archived=repo_facts.archived,
        project=project_of(repo_facts.url),
    )
    tools.allowed_urls.add(url)


def _proposals_for_check(check: Check) -> list[WriteProposal]:
    """Build typed write proposals for one validated alternatives `Check`."""
    marks: dict[str, str | None] = {
        AlternativesRecordKey.CHECKED_AT: check.checked_at.isoformat(),
        AlternativesRecordKey.BODY_HASH: body_hash_of(check.new_body),
        AlternativesRecordKey.VERDICT: check.verdict.value,
        AlternativesRecordKey.TOOL: check.tool.url if check.tool else None,
        AlternativesRecordKey.TOOL_ID: check.tool.canonical_id if check.tool else None,
        AlternativesRecordKey.ADR_HASH: check.adr_hash,
        AlternativesRecordKey.FAILED_AT: None,
        AlternativesRecordKey.FAILED_ERROR: None,
    }
    if AlternativesRecordKey.FAILED_REASON in check.item.job_record:
        marks[AlternativesRecordKey.FAILED_REASON] = None
    if check.tool_name or AlternativesRecordKey.TOOL_NAME in check.item.job_record:
        marks[AlternativesRecordKey.TOOL_NAME] = check.tool_name
    if check.adr_conflict is not None:
        marks[AlternativesRecordKey.ADR_CONFLICT] = json.dumps(
            {
                "adr": f"{check.adr_conflict.adr:04d}",
                "option": check.adr_conflict.option,
                "quote": check.adr_conflict.quote,
            },
            sort_keys=True,
        )
    elif AlternativesRecordKey.ADR_CONFLICT in check.item.job_record:
        marks[AlternativesRecordKey.ADR_CONFLICT] = None
    links = check.references.links if check.writes_references else ()
    recorded = AlternativesRecordKey.REFS in check.item.job_record
    if check.writes_references and (links or recorded):
        marks[AlternativesRecordKey.REFS] = " ".join(link.url for link in links) or None
    marks |= _brain_used_mark(check)

    proposals = [
        WriteProposal(
            kind=AlternativesWriteKind.UPDATE_BODY.value,
            item=check.item.number,
            payload={
                "result": check.verdict.value,
                "marks": marks,
                "body": check.new_body,
            },
        )
    ]
    if _posts_comment(check):
        proposals.append(
            WriteProposal(
                kind=AlternativesWriteKind.COMMENT.value,
                item=check.item.number,
                payload={
                    "key": f"alternatives-{check.item.number}",
                    "body": check.comment,
                    "facts": {
                        "verdict": check.verdict.value,
                        "tool": check.tool.url if check.tool else "",
                        "body_hash": body_hash_of(check.new_body),
                    },
                },
            )
        )
    return proposals


def _proposals_for_failure(failure: CheckFailure) -> list[WriteProposal]:
    """Build typed write proposals for one `CheckFailure`."""
    return [
        WriteProposal(
            kind=AlternativesWriteKind.RECORD_FAILURE.value,
            item=failure.item.number,
            payload={
                "marks": {
                    AlternativesRecordKey.FAILED_AT: failure.failed_at.isoformat(),
                    AlternativesRecordKey.FAILED_ERROR: failure.error_class,
                    AlternativesRecordKey.FAILED_REASON: failure.reason_code,
                }
            },
        )
    ]


def _outcome_from_agent_result(
    store: RoadmapStore,
    repo: str,
    item: Item,
    state: AlternativesState,
    folders: RunFolders,
    adrs: tuple[Adr, ...],
    inventory: Inventory | None,
    now: datetime,
) -> Check | CheckFailure:
    """Read and strictly validate `out/result.json` as data, then construct `Check` or
    `CheckFailure`."""
    raw_result = read_run_file(
        folders,
        folders.out,
        ALTERNATIVES_RESULT_FILE,
        limit=CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    )
    try:
        agent_result = AlternativesAgentResult.model_validate_json(raw_result)
    except ValidationError as exc:
        raise PhaseOutputError(f"Invalid alternatives result file: {exc}") from exc

    if agent_result.status != "ok":
        return CheckFailure(
            item,
            agent_result.reason or agent_result.error or "stopped",
            agent_result.error_class or agent_result.error or "AgentStopped",
            now,
            failure_class=(
                FailureClass(agent_result.failure_class) if agent_result.failure_class else None
            ),
            reason_code=agent_result.reason_code,
            band=Band(agent_result.band) if agent_result.band else None,
            searches=len(agent_result.searches),
            returns=agent_result.returns,
            tool_calls=agent_result.tool_calls,
        )
    if agent_result.reply is None:
        raise PhaseOutputError("Invalid alternatives result file: status ok requires reply.")
    pages = PageFetch(TOOLSET_ALTERNATIVES)
    pages.fetched.update(agent_result.fetched_urls)
    tools = AlternativesTools(
        store=store,
        allowed_urls=set(agent_result.allowed_urls),
        given_urls=dict(agent_result.given_urls),
        facts={f.url: f.to_facts() for f in agent_result.facts},
        searches=[Search(s.query, s.results) for s in agent_result.searches],
        pages=pages,
        adrs=adrs,
    )
    _hydrate_github_facts(store, agent_result.reply, tools)
    chain = chain_of(REPLY_FIXABLE, load_settings())
    band = Band(agent_result.band) if agent_result.band is not None else None
    try:
        return replace(
            validate_reply(
                item,
                agent_result.reply,
                tools,
                now,
                adrs,
                inventory=inventory,
                returns=agent_result.returns,
                chain=chain,
                band=band,
                repo=repo,
                brain_used=state.brain_used,
                adr_conflicts_mode=state.adr_conflicts_mode,  # type: ignore[arg-type]
            ),
            tool_calls=agent_result.tool_calls,
        )
    except (httpx2.HTTPError, ValidationError) as exc:
        error = type(exc).__name__
        return CheckFailure(
            item,
            MESSAGES.roadmap.alternatives_reason_inventory.format(error=error),
            error,
            now,
            searches=len(tools.searches),
            returns=agent_result.returns,
            tool_calls=agent_result.tool_calls,
        )


def _apply_publish_outcome(
    store: RoadmapStore,
    repo: str,
    item: Item,
    outcome: Check | CheckFailure,
    caps: Mapping[str, int] | None,
) -> None:
    """Apply `outcome` through `CappedAlternativesPublisher` and emit telemetry."""
    publisher = CappedAlternativesPublisher(store, repo, expected_item=item.number, caps=caps)
    writer_logger = AlternativesWriter(store, repo)
    with attempt_context():
        if isinstance(outcome, CheckFailure):
            publisher.publish_proposals(_proposals_for_failure(outcome), item_obj=item)
            writer_logger._log(outcome)
            return
        if not _unchanged_since_read(store, outcome):
            return
        publisher.publish_proposals(_proposals_for_check(outcome), item_obj=item)
        links = outcome.references.links if outcome.writes_references else ()
        for link in links:
            count(link.provider, Result.LINKED)
        emit(ROADMAP_ALTERNATIVES_TOTAL, 1, {"verdict": outcome.verdict.value})
        emit(
            ROADMAP_ALTERNATIVES_SEARCHES,
            len(outcome.searches),
            {"verdict": outcome.verdict.value},
        )
        writer_logger._log(outcome)


def publish_alternatives(
    store: RoadmapStore,
    *,
    repo: str,
    work_dir: Path,
    confirm: bool = True,
    reference_step: ReferenceStep | None = None,
    caps: Mapping[str, int] | None = None,
) -> AlternativesPlan:
    """Publish phase: read `state/state.json` and `out/result.json` as data, validate against
    `AlternativesReply`, and apply capped typed writes to GitHub (#5506)."""
    folders = RunFolders(work_dir)
    raw_state = read_run_file(
        folders,
        folders.state,
        CONST_ROADMAP_PHASE_STATE_FILE,
        limit=CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    )
    try:
        state = AlternativesState.model_validate_json(raw_state)
    except ValidationError as exc:
        raise PhaseOutputError(f"Invalid alternatives state file: {exc}") from exc

    if state.off_reason:
        return AlternativesPlan(repo=repo, off_reason=state.off_reason)
    if not state.selected or state.item_data is None:
        return AlternativesPlan(repo=repo)

    item = state.item_data.to_item()
    now = datetime.fromisoformat(state.checked_at)
    adrs = tuple(entry.to_adr() for entry in state.adrs)
    inventory = state.inventory.to_inventory() if state.inventory is not None else None

    if state.skip_class is not None:
        outcome: Check | CheckFailure = _skip_check(item, state.skip_class, now)
    else:
        outcome = _outcome_from_agent_result(
            store, repo, item, state, folders, adrs, inventory, now
        )

    settings = load_settings()
    with ExitStack() as opened:
        if isinstance(outcome, Check):
            ref_mode: RowMode = state.references_mode  # type: ignore[assignment]
            step = reference_step or opened.enter_context(
                open_reference_step(
                    store,
                    mode=ref_mode,
                    private=False,
                    optional=configured_optional_providers(settings),
                    relevance=relevance_of(settings),
                )
            )
            outcome = _with_references(store, outcome, step, inventory, repo)
        if confirm:
            _apply_publish_outcome(store, repo, item, outcome, caps)

    if isinstance(outcome, CheckFailure):
        return AlternativesPlan(repo=repo, failures=[outcome])
    return AlternativesPlan(repo=repo, checks=[outcome])


__all__ = [
    "ALTERNATIVES_RESULT_FILE",
    "DECLARED_ALTERNATIVES_WRITE_KINDS",
    "DEFAULT_ALTERNATIVES_WRITE_CAPS",
    "AlternativesAgentResult",
    "AlternativesInput",
    "AlternativesPhaseReport",
    "AlternativesState",
    "AlternativesWriteKind",
    "CappedAlternativesPublisher",
    "PublishOutcome",
    "WriteProposal",
    "agent_alternatives",
    "prepare_alternatives",
    "publish_alternatives",
]
