"""The cached state of a GitHub issue in the project brain (#6013, #7292).

The shared tier holds each issue that a Service row reads in a public repository, under the key
`valkey:roadmap:v1:issue:<owner>/<name>:<number>` with the casefolded name of `RepoRef.key`, so
rows share the issue and read GitHub only on a miss or after one hour. The key is under
`CONST_VALKEY_ROADMAP_PREFIX`, which the `sweep` ACL user of `valkey-devops` writes and the `brain`
user reads (#4704). The mapping keeps no copy in the process: a webhook delivery changes an entry
from another process.

The shared tier holds the issues of a private repository only for the process that sends
`SWEEP_USER` (ADR 0071 item 8). A read and a write of an entry take the visibility of the
repository from the one check of the module `visibility`, in this order:

1. `private`, the answer that the caller holds, such as the `repository.private` of a signed
   webhook delivery.
2. The answer that the process holds from an earlier check.
3. `is_private`, the read of GitHub of the caller. The cache sends it only after Valkey answered
   one `GET` of the key prefix, which holds no value and names no repository. So a process with
   no Valkey sends no visibility read.

A caller that gives no `private` and no `is_private`, in a process that holds no answer, gets an
unknown answer. For a private or an unknown answer, the cache sends no command of the entry: a
read gives None, so its caller reads GitHub, and a write does not occur. `for_user` makes a
private answer public for the process that sends `SWEEP_USER`, as the snapshot store has it. Each
read and each write counts one result on `devops_cli_brain_reads_total` or
`devops_cli_brain_writes_total` with the store `issue`.

`forget_issue` removes the entry of a number that is no issue of the repository: GitHub answered
its read with no issue, or with another issue (#7331). The store that reads the issue also leaves
an entry unused, and removes it, when its record names another number or another repository.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Final

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from devops_cli.config.constants import (
    CONST_VALKEY_ROADMAP_PREFIX,
    BrainRead,
    BrainStore,
    BrainWrite,
)
from devops_cli.config.defaults import (
    DEFAULT_BRAIN_ISSUE_MAX_AGE_SECONDS,
    DEFAULT_BRAIN_ISSUE_TTL_SECONDS,
)
from devops_cli.github.repo_ref import RepoRef
from devops_cli.models.webhooks import WebhookIssue, WebhookPullRequest
from devops_cli.roadmap.stores.store import (
    GitHubState,
    IssueRecord,
    decode_job_record,
    split_record,
    written_elsewhere,
)

# The modules `visibility`, `valkey.cache` and `valkey.tiered` are imported in the functions that
# use them: the GitHub store imports this module, and the help of a command loads no cachetools.
if TYPE_CHECKING:
    from devops_cli.valkey.cache import ValkeyCacheTier
    from devops_cli.valkey.tiered import TieredMapping

# The key prefixes of cached issues and pull requests. No key has these names, so a `GET` of
# `_ISSUE_PREFIX` holds no value.
_ISSUE_PREFIX: Final = f"{CONST_VALKEY_ROADMAP_PREFIX}:issue"
_PULL_REQUEST_PREFIX: Final = f"{CONST_VALKEY_ROADMAP_PREFIX}:pull_request"
# Scan bounds when removing the cached issues of a private repository (#7298): each `SCAN`
# asks for at most 500 keys, and one removal stops after 5 seconds or 10,000 scanned keys.
_REMOVE_SCAN_COUNT: Final[int] = 500
_REMOVE_SCAN_BUDGET_SECONDS: Final[float] = 5.0
_REMOVE_SCAN_MAX_KEYS: Final[int] = 10_000

_REMOVED_LOCK = threading.Lock()
_removed_private: dict[str, tuple[int, float]] = {}


class CachedIssue(BaseModel):
    """The cached state of a GitHub issue in the project brain."""

    model_config = ConfigDict(frozen=True)

    record: IssueRecord
    etag: str | None = None
    checked_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    def is_fresh(
        self,
        max_age: float = DEFAULT_BRAIN_ISSUE_MAX_AGE_SECONDS,
        now: datetime | None = None,
    ) -> bool:
        """Whether the entry's check time is younger than `max_age`."""
        current = datetime.now(UTC) if now is None else now
        return (current - self.checked_at).total_seconds() < max_age


_CACHED_ISSUE_ADAPTER: TypeAdapter[CachedIssue] = TypeAdapter(CachedIssue)


class PullRequestRecord(BaseModel):
    """The cached fields of a GitHub pull request in the project brain (#6630)."""

    model_config = ConfigDict(frozen=True)

    number: int
    title: str = ""
    state: GitHubState = GitHubState.OPEN
    draft: bool = False
    head_ref: str | None = None
    head_sha: str | None = None
    labels: tuple[str, ...] = ()
    updated_at: datetime | None = None


class CachedPullRequest(BaseModel):
    """The cached state of a GitHub pull request in the project brain (#6630)."""

    model_config = ConfigDict(frozen=True)

    record: PullRequestRecord
    checked_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    def is_fresh(
        self,
        max_age: float = DEFAULT_BRAIN_ISSUE_MAX_AGE_SECONDS,
        now: datetime | None = None,
    ) -> bool:
        """Whether the entry's check time is younger than `max_age`."""
        current = datetime.now(UTC) if now is None else now
        return (current - self.checked_at).total_seconds() < max_age


_CACHED_PULL_REQUEST_ADAPTER: TypeAdapter[CachedPullRequest] = TypeAdapter(CachedPullRequest)


def _pull_request_cache(repo: str | RepoRef) -> TieredMapping[CachedPullRequest]:
    """A `TieredMapping[CachedPullRequest]` for `repo`, backed by the shared cache tier under
    `valkey:roadmap:v1:pull_request:<owner>/<name>` (#6630)."""
    from devops_cli.valkey.tiered import TieredMapping

    ref = repo if isinstance(repo, RepoRef) else RepoRef(repo)
    return TieredMapping(
        f"{_PULL_REQUEST_PREFIX}:{ref.key}",
        _CACHED_PULL_REQUEST_ADAPTER,
        ttl=DEFAULT_BRAIN_ISSUE_TTL_SECONDS,
        store=BrainStore.PULL_REQUEST,
        entries=0,
    )


def pull_request_key(repo: str | RepoRef, number: int) -> str:
    """The Valkey key of cached pull request `number` of `repo`,
    `valkey:roadmap:v1:pull_request:<owner>/<name>:<number>` (#6630)."""
    return _pull_request_cache(repo).shared_key(str(number))


def _issue_cache(repo: str | RepoRef) -> TieredMapping[CachedIssue]:
    """A `TieredMapping[CachedIssue]` for `repo`, backed by the shared cache tier. Its prefix
    holds the casefolded name of the repository, as the key of the shared snapshot does, and the
    `:` after the name ends the repository part: the keys of `o/n` are no keys of `o/nn`. The
    mapping has no visibility check, so only `cached_issue` and `remember_issue` use it."""
    from devops_cli.valkey.tiered import TieredMapping

    ref = repo if isinstance(repo, RepoRef) else RepoRef(repo)
    return TieredMapping(
        f"{_ISSUE_PREFIX}:{ref.key}",
        _CACHED_ISSUE_ADAPTER,
        ttl=DEFAULT_BRAIN_ISSUE_TTL_SECONDS,
        store=BrainStore.ISSUE,
        entries=0,
    )


def issue_key(repo: str | RepoRef, number: int) -> str:
    """The Valkey key of the cached issue `number` of `repo`,
    `valkey:roadmap:v1:issue:<owner>/<name>:<number>`, with the casefolded name of `RepoRef.key`,
    so each spelling of a name gives one key."""
    return _issue_cache(repo).shared_key(str(number))


def _tier_answers() -> bool:
    """Whether the shared tier answers now: one `GET` of the key prefix of the cached issues,
    which holds no value and names no repository. A process with no tier, an open breaker and a
    failed command give False."""
    from devops_cli.valkey.cache import shared_cache_tier

    tier = shared_cache_tier()
    return tier is not None and tier.get_with_ttl(_ISSUE_PREFIX) is not None


def _already_removed(repo_key: str, gen: int, now: float) -> bool:
    """Whether `repo_key` already ran private removal in this process generation and window."""
    with _REMOVED_LOCK:
        held = _removed_private.get(repo_key)
        if held is None:
            return False
        if held[0] == gen and now < held[1]:
            return True
        del _removed_private[repo_key]
        return False


def _record_removal(repo_key: str, gen: int, ttl: float) -> None:
    """Record that `repo_key` ran private removal in generation `gen` until `clock + ttl`."""
    from devops_cli.config.defaults import DEFAULT_BRAIN_MEMORY_ENTRIES
    from devops_cli.core import clock

    with _REMOVED_LOCK:
        if len(_removed_private) >= DEFAULT_BRAIN_MEMORY_ENTRIES:
            _removed_private.pop(next(iter(_removed_private)))
        _removed_private[repo_key] = (gen, clock.monotonic() + ttl)


def reset_issue_removals() -> None:
    """Drop the per-process record of private repository issue removals."""
    with _REMOVED_LOCK:
        _removed_private.clear()


def _clear_removal(repo_key: str) -> None:
    """Clear the removal record when a repository is readable as public in this process."""
    with _REMOVED_LOCK:
        _removed_private.pop(repo_key, None)


def _count_scan_budget_error() -> None:
    """Count a budget stop during private-issue removal against the Valkey error counter."""
    from devops_cli.config.constants import ValkeyCacheError
    from devops_cli.telemetry.instruments import VALKEY_CACHE_ERRORS_TOTAL, emit

    emit(VALKEY_CACHE_ERRORS_TOTAL, 1, {"op": "scan", "error": ValkeyCacheError.BUDGET.value})


def _remove_prefix(
    tier: ValkeyCacheTier,
    prefix: str,
    repo_key: str,
    store: BrainStore,
    started: float,
    scanned: int,
) -> tuple[bool, int]:
    """Scan and unlink keys matching `{prefix}:{repo_key}:*` within the shared removal budget."""
    from devops_cli.core import clock
    from devops_cli.valkey.tiered import count_write

    pattern = f"{prefix}:{repo_key}:*"
    removed = 0
    cursor = 0
    completed = True
    while True:
        step = tier.scan(cursor, pattern, _REMOVE_SCAN_COUNT)
        if step is None:
            completed = False
            break
        cursor, found = step
        scanned += len(found)
        if (
            scanned > _REMOVE_SCAN_MAX_KEYS
            or clock.monotonic() - started > _REMOVE_SCAN_BUDGET_SECONDS
        ):
            _count_scan_budget_error()
            completed = False
            break
        if found:
            unlinked = tier.unlink(*found)
            if unlinked is None:
                completed = False
                break
            removed += unlinked
        if cursor == 0:
            break
    if removed:
        count_write(store, BrainWrite.REMOVED)
    return completed, scanned


def _remove_private(repo_key: str) -> bool:
    """Remove each cached issue and pull request key of `repo_key` from the shared tier within
    bounded scan cost (#7298, #6630).

    Returns True when the scan completed without a tier failure or budget limit.
    """
    from devops_cli.core import clock
    from devops_cli.valkey.cache import shared_cache_tier

    tier = shared_cache_tier()
    if tier is None:
        return True
    started = clock.monotonic()
    scanned = 0
    for prefix, store in (
        (_ISSUE_PREFIX, BrainStore.ISSUE),
        (_PULL_REQUEST_PREFIX, BrainStore.PULL_REQUEST),
    ):
        completed, scanned = _remove_prefix(tier, prefix, repo_key, store, started, scanned)
        if not completed:
            return False
    return True


def _refusal(
    repo: str | RepoRef, private: bool | None, is_private: Callable[[], bool] | None
) -> tuple[BrainRead, BrainWrite] | None:
    """None when the shared tier takes the entries of `repo` from this process: the visibility is
    public as the tier takes it for the ACL user of the process (`for_user`). Else the results
    that a read and a write of an entry count; for a private answer without `SWEEP_USER`, existing
    issue keys of `repo` are removed once per answer window (#7298). The answer is `private` of
    the caller, else the answer that the process holds, else the answer of `is_private`, which
    the cache reads only after Valkey answered. When Valkey does not answer, a read counts
    `fallback`, or `source` when the process has no shared tier, and a write counts `skipped`.
    With none of these answers, the answer is unknown."""
    from devops_cli.config.defaults import (
        DEFAULT_BRAIN_VISIBILITY_FAILURE_TTL_SECONDS,
        DEFAULT_BRAIN_VISIBILITY_TTL_SECONDS,
    )
    from devops_cli.core import clock
    from devops_cli.roadmap.stores.visibility import (
        Visibility,
        configured_valkey_user,
        for_user,
        held_visibility,
        visibility_generation,
        visibility_of,
    )

    ref = repo if isinstance(repo, RepoRef) else RepoRef(repo)
    name = ref.display
    answer: Visibility | None
    if private is not None:
        answer = Visibility.PRIVATE if private else Visibility.PUBLIC
    else:
        answer = held_visibility(name)
    if answer is None:
        if is_private is None:
            answer = Visibility.UNKNOWN
        elif _tier_answers():
            answer = visibility_of(name, is_private)
        else:
            from devops_cli.valkey.cache import shared_cache_tier, shared_cache_tier_failed

            no_tier = shared_cache_tier() is None and not shared_cache_tier_failed()
            return (BrainRead.SOURCE if no_tier else BrainRead.FALLBACK), BrainWrite.SKIPPED
    shared = for_user(answer, configured_valkey_user())
    if shared is Visibility.PUBLIC:
        _clear_removal(ref.key)
        return None
    if shared is Visibility.PRIVATE:
        gen = visibility_generation()
        if not _already_removed(ref.key, gen, clock.monotonic()):
            done = _remove_private(ref.key)
            ttl = (
                DEFAULT_BRAIN_VISIBILITY_TTL_SECONDS
                if done
                else DEFAULT_BRAIN_VISIBILITY_FAILURE_TTL_SECONDS
            )
            _record_removal(ref.key, gen, ttl)
        return BrainRead.PRIVATE, BrainWrite.PRIVATE
    return BrainRead.UNKNOWN, BrainWrite.UNKNOWN


def cached_issue(
    repo: str | RepoRef,
    number: int,
    *,
    private: bool | None = None,
    is_private: Callable[[], bool] | None = None,
) -> CachedIssue | None:
    """Read the cached issue from the brain, or None when it is missing, when the tier fails, or
    when the shared tier does not take the repository from this process (a private or an unknown
    answer of the visibility, which sends no command of the entry). `private` is the answer that
    the caller holds, and `is_private` is its read of GitHub (see the module docstring)."""
    refused = _refusal(repo, private, is_private)
    if refused is not None:
        from devops_cli.valkey.tiered import count_read

        count_read(BrainStore.ISSUE, refused[0])
        return None
    try:
        return _issue_cache(repo)[str(number)]
    except KeyError:
        return None


def remember_issue(
    repo: str | RepoRef,
    entry: CachedIssue,
    *,
    private: bool | None = None,
    is_private: Callable[[], bool] | None = None,
) -> None:
    """Write `entry` into the brain cache under its issue number. A private or an unknown answer
    of the visibility writes nothing, and so does a tier that does not answer before the
    visibility read of the cache. `private` is the answer that the caller holds, and `is_private`
    is its read of GitHub (see the module docstring)."""
    refused = _refusal(repo, private, is_private)
    if refused is not None:
        from devops_cli.valkey.tiered import count_write

        count_write(BrainStore.ISSUE, refused[1])
        return
    _issue_cache(repo)[str(entry.record.number)] = entry


def forget_issue(
    repo: str | RepoRef,
    number: int,
    *,
    private: bool | None = None,
    is_private: Callable[[], bool] | None = None,
) -> None:
    """Remove the entry of issue `number` from the brain cache: GitHub answered a read of that
    number with no issue of the repository (#7331). The cache sends the removal only when the
    shared tier takes the entries of the repository from this process, by the rule of
    `cached_issue`: else the tier holds no entry to remove. `private` is the answer that the
    caller holds, and `is_private` is its read of GitHub (see the module docstring). A removal
    counts no result."""
    if _refusal(repo, private, is_private) is None:
        del _issue_cache(repo)[str(number)]


def issue_from_event(repo: str | RepoRef, issue: WebhookIssue) -> CachedIssue:
    """Build a `CachedIssue` from the `WebhookIssue` of an issue event. The block of the body is
    read as the record of this issue, as the GitHub store reads it: a block that was written for
    another issue gives an empty job record and `foreign_record` (#7347)."""
    ref = repo if isinstance(repo, RepoRef) else RepoRef(repo)
    number = issue.number or 0
    clean_body, held = split_record(issue.body, issue=f"#{issue.number}")
    job_record = decode_job_record(held, issue=f"#{issue.number}", number=number)
    state = GitHubState.CLOSED if issue.state.lower() == "closed" else GitHubState.OPEN
    labels = tuple(lbl.name for lbl in issue.labels if lbl.name)
    record = IssueRecord(
        number=number,
        title=issue.title,
        url=f"https://github.com/{ref.display}/issues/{issue.number}",
        body=clean_body,
        state=state,
        state_reason=issue.state_reason,
        labels=labels,
        pull_request=issue.pull_request is not None,
        updated_at=issue.updated_at,
        job_record=job_record,
        foreign_record=written_elsewhere(held, number=number),
    )
    return CachedIssue(record=record, etag=None, checked_at=datetime.now(UTC))


def cached_pull_request(
    repo: str | RepoRef,
    number: int,
    *,
    private: bool | None = None,
    is_private: Callable[[], bool] | None = None,
) -> CachedPullRequest | None:
    """Read the cached pull request from the brain, or None on miss, tier failure, or private/unknown
    visibility (#6630)."""
    refused = _refusal(repo, private, is_private)
    if refused is not None:
        from devops_cli.valkey.tiered import count_read

        count_read(BrainStore.PULL_REQUEST, refused[0])
        return None
    try:
        return _pull_request_cache(repo)[str(number)]
    except KeyError:
        return None


def remember_pull_request(
    repo: str | RepoRef,
    entry: CachedPullRequest,
    *,
    private: bool | None = None,
    is_private: Callable[[], bool] | None = None,
) -> None:
    """Write `entry` into the brain cache under its pull request number. A private or unknown
    repository writes nothing (#6630)."""
    refused = _refusal(repo, private, is_private)
    if refused is not None:
        from devops_cli.valkey.tiered import count_write

        count_write(BrainStore.PULL_REQUEST, refused[1])
        return
    _pull_request_cache(repo)[str(entry.record.number)] = entry


def forget_pull_request(
    repo: str | RepoRef,
    number: int,
    *,
    private: bool | None = None,
    is_private: Callable[[], bool] | None = None,
) -> None:
    """Remove the cached pull request entry of `number` when the shared tier accepts `repo`."""
    if _refusal(repo, private, is_private) is None:
        del _pull_request_cache(repo)[str(number)]


def pull_request_from_event(
    pull_request: WebhookPullRequest,
) -> CachedPullRequest:
    """Build a `CachedPullRequest` from the `WebhookPullRequest` of a delivery (#6630)."""
    number = pull_request.number or 0
    raw_state = (pull_request.state or "open").lower()
    state = GitHubState.CLOSED if raw_state == "closed" else GitHubState.OPEN
    head_ref = pull_request.head.ref if pull_request.head is not None else None
    head_sha = pull_request.head.sha if pull_request.head is not None else None
    labels = tuple(lbl.name for lbl in pull_request.labels if lbl.name)
    record = PullRequestRecord(
        number=number,
        title=pull_request.title,
        state=state,
        draft=pull_request.draft,
        head_ref=head_ref,
        head_sha=head_sha,
        labels=labels,
        updated_at=pull_request.updated_at,
    )
    return CachedPullRequest(record=record, checked_at=datetime.now(UTC))
