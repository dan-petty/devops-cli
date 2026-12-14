"""The Valkey item read model in `valkey-roadmap` (#4582, ADR 0029, ADR 0047).

The roadmap Service read API answers from `valkey-roadmap` with no GitHub request. This module
writes each open item to its hash key and atomically swaps the set of open issue numbers through
`roadmap_state_tier()`, never through the cache tier (`valkey-devops`, ADR 0023):

- `roadmap:v1:item:<owner>/<name>:<n>`: hash of read-API fields, job record marks, and `updated_at`
  with a 1-day TTL (86400 seconds) refreshed on every write. No issue body is ever stored.
- `roadmap:v1:items:<owner>/<name>`: set of open issue numbers, replaced atomically via `RENAME`
  from a temporary key starting with `roadmap:v1:items:` so the `router` ACL admits the swap.

GitHub stays the source of truth: any Valkey error logs one warning line and lets the listing round
or webhook delivery continue.
"""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from typing import Any, Final

from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.models.webhooks import GitHubWebhookPayload, issue_left
from devops_cli.roadmap.stores.store import (
    GitHubState,
    IssueRecord,
    decode_job_record,
    field_values,
    split_record,
    written_elsewhere,
)
from devops_cli.valkey.cache import ValkeyCacheTier, roadmap_state_tier

logger = logging.getLogger(__name__)

# One-day TTL for each item hash, refreshed on every listing round and every `issues` delivery.
ITEM_READ_MODEL_TTL_SECONDS: Final[int] = 86_400

_KIND_ITEM: Final = "item"
_KIND_ITEMS: Final = "items"


def _repo_ref(repo: str | RepoRef) -> RepoRef:
    return repo if isinstance(repo, RepoRef) else RepoRef(repo)


def item_key(repo: str | RepoRef, number: int) -> str:
    """The `valkey-roadmap` hash key `roadmap:v1:item:<owner>/<name>:<number>` via `RepoRef.key`."""
    return _repo_ref(repo).valkey_key(_KIND_ITEM, str(number))


def open_items_key(repo: str | RepoRef) -> str:
    """The `valkey-roadmap` open-set key `roadmap:v1:items:<owner>/<name>` via `RepoRef.key`."""
    return _repo_ref(repo).valkey_key(_KIND_ITEMS)


def temp_open_items_key(repo: str | RepoRef, *, token: str | None = None) -> str:
    """Temporary set key `roadmap:v1:items:<owner>/<name>:tmp-<token>` for atomic `RENAME`."""
    suffix = token if token is not None else uuid.uuid4().hex
    return _repo_ref(repo).valkey_key(_KIND_ITEMS, f"tmp-{suffix}")


def _iso_utc(moment: datetime | None) -> str:
    if moment is None:
        return ""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC).isoformat()
    return moment.astimezone(UTC).isoformat()


def item_hash_fields(record: IssueRecord) -> dict[str, str]:
    """Serialize read-API fields, job record marks, and timestamps of `record` with no issue body."""
    derived = field_values(record.labels, record.job_record)
    marks = {str(k): v for k, v in record.job_record.items() if v is not None}
    return {
        "number": str(record.number),
        "title": record.title,
        "url": record.url,
        "state": record.state.value,
        "state_reason": record.state_reason or "",
        "labels": json.dumps(list(record.labels)),
        "milestone": record.milestone or "",
        "status": derived.get("status") or "",
        "priority": derived.get("priority") or "",
        "value": derived.get("value") or "",
        "effort": derived.get("effort") or "",
        "owner": derived.get("owner") or "",
        "job_record": json.dumps(marks, sort_keys=True),
        "updated_at": _iso_utc(record.updated_at),
        "created_at": _iso_utc(record.created_at),
        "parent": "" if record.parent is None else str(record.parent),
        "sub_issues": str(record.sub_issues),
        "sub_issues_completed": str(record.sub_issues_completed),
        "blocked_by": str(record.blocked_by),
    }


def _hset_command(key: str, fields: dict[str, str]) -> list[str]:
    command = ["HSET", key]
    for field_name, field_value in fields.items():
        command.extend((field_name, field_value))
    return command


def _active_tier(tier: ValkeyCacheTier | None) -> ValkeyCacheTier | None:
    return tier if tier is not None else roadmap_state_tier()


def write_listing_read_model(
    repo: str | RepoRef,
    records: Iterable[IssueRecord],
    *,
    tier: ValkeyCacheTier | None = None,
    temp_token: str | None = None,
) -> bool:
    """Write every open non-PR issue hash and atomically swap the open-number set via `RENAME`.

    Uses `roadmap_state_tier()` (never `shared_cache_tier()`). On any Valkey error, logs one
    warning line and returns False without interrupting the caller.
    """
    state_tier = _active_tier(tier)
    if state_tier is None:
        return False

    ref = _repo_ref(repo)
    open_records = [
        record for record in records if not record.pull_request and record.state is GitHubState.OPEN
    ]
    set_key = open_items_key(ref)
    tmp_key = temp_open_items_key(ref, token=temp_token)

    commands: list[Sequence[Any]] = []
    for record in open_records:
        key = item_key(ref, record.number)
        commands.append(_hset_command(key, item_hash_fields(record)))
        commands.append(["EXPIRE", key, ITEM_READ_MODEL_TTL_SECONDS])

    if open_records:
        commands.append(["SADD", tmp_key, *(str(record.number) for record in open_records)])
        commands.append(["RENAME", tmp_key, set_key])
    else:
        commands.append(["UNLINK", set_key])

    try:
        state_tier.client.pipeline(commands)
    except ValkeyError as exc:
        logger.warning("Failed to write item read model for %s: %s", ref.key, exc)
        return False
    return True


def _webhook_labels(action: str | None, payload: GitHubWebhookPayload) -> tuple[str, ...]:
    """Labels carried by `payload.issue` merged with top-level `payload.label.name`."""
    issue = payload.issue
    names = [label.name for label in issue.labels] if issue is not None else []
    extra = payload.label.name if payload.label is not None else None
    if extra:
        if action == "unlabeled":
            names = [name for name in names if name != extra]
        elif extra not in names:
            names.append(extra)
    return tuple(names)


def update_item_from_webhook(
    repo: str | RepoRef,
    event: str,
    action: str | None,
    payload: GitHubWebhookPayload | None,
    *,
    tier: ValkeyCacheTier | None = None,
) -> bool:
    """Update the item read model from a signed `issues` webhook delivery with no GitHub request.

    Logs one warning line on any Valkey error and returns False without stopping the delivery.
    """
    if event != "issues" or payload is None:
        return False
    issue = payload.issue
    if issue is None or issue.number is None or issue.pull_request is not None:
        return False

    state_tier = _active_tier(tier)
    if state_tier is None:
        return False

    ref = _repo_ref(repo)
    key = item_key(ref, issue.number)
    set_key = open_items_key(ref)

    if issue_left(event, action):
        commands: list[Sequence[Any]] = [
            ["SREM", set_key, str(issue.number)],
            ["UNLINK", key],
        ]
    else:
        _, raw_record = split_record(issue.body)
        foreign = written_elsewhere(raw_record, number=issue.number)
        decoded = {} if foreign else decode_job_record(raw_record, issue=f"#{issue.number}")
        state = GitHubState.CLOSED if issue.state.lower() == "closed" else GitHubState.OPEN
        record = IssueRecord(
            number=issue.number,
            title=issue.title,
            url=f"https://github.com/{ref.display}/issues/{issue.number}",
            body="",
            state=state,
            state_reason=issue.state_reason,
            labels=_webhook_labels(action, payload),
            updated_at=issue.updated_at,
            job_record=decoded,
            foreign_record=foreign,
        )
        commands = [
            _hset_command(key, item_hash_fields(record)),
            ["EXPIRE", key, ITEM_READ_MODEL_TTL_SECONDS],
            ["SADD" if state is GitHubState.OPEN else "SREM", set_key, str(issue.number)],
        ]

    try:
        state_tier.client.pipeline(commands)
    except ValkeyError as exc:
        logger.warning("Failed to update item read model for %s#%d: %s", ref.key, issue.number, exc)
        return False
    return True


__all__ = [
    "ITEM_READ_MODEL_TTL_SECONDS",
    "item_hash_fields",
    "item_key",
    "open_items_key",
    "temp_open_items_key",
    "update_item_from_webhook",
    "write_listing_read_model",
]
