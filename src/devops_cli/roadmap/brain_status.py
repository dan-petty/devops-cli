"""What `devops brain status` tells of the brain endpoint of a workstation (#11657).

`brain_status` asks the endpoint for the identifier of one row of `brain_list`, because only the
answer of a tool carries the contract and the highest record schema of the server. It drops the row,
so the status needs no visibility check. The call also goes out while the
breaker is open: a person asks after a repair. Its outcome sets the breaker as that of each other
call does, so the next read goes out at once when the endpoint answers again.

With a URL, the status also tells of the push of the memory notes (#11839). The record of the last
push and the quarantine are files of the workstation, so an outage hides neither. The decision
entries with no `recorded_in` come from the ids of the client. An endpoint of a release before
#11839 does not tell them, and their number is then unknown.

No field holds the token. `cause` is the text of the client error, which names no secret.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any, Final

from devops_cli.config.settings import load_settings
from devops_cli.exceptions.roadmap import BrainEndpointError
from devops_cli.roadmap.brain_client import ask_brain, endpoint_url
from devops_cli.roadmap.brain_gate import load_private_rules, private_rule_file
from devops_cli.roadmap.brain_push_runs import PushRecord, last_push
from devops_cli.roadmap.brain_remote import own_brain_ids
from devops_cli.roadmap.brain_writes import quarantine_lines
from devops_cli.security.gitleaks import find_gitleaks_domain_config

REACHABLE: Final = "reachable"
NOT_CONFIGURED: Final = "not configured"
# The routine that records a decision claim.
RECORD_ROUTINE: Final = "Cadence F of docs/ROUTINE_TASKS.md of devops-cli"
# The host of the endpoint in the line that a person runs, when the settings name no domain.
_NO_DOMAIN: Final = "<domain>"


@dataclass(frozen=True)
class BrainStatus:
    """The state of the endpoint. `state` is `reachable`, `not configured`, or the outcome of the
    call that failed: `refused`, `unavailable`, `store_unavailable` or `error`. `command` is the
    line that sets the URL. `private_rule_file` tells if the hook `gitleaks-domain` has one, and
    `gate_rule_file` names the file whose rules the gate of a write reads (None for no rule).
    `last_push` is None when no record tells it, and a number is None when it is unknown."""

    state: str
    private_rule_file: bool
    gate_rule_file: str | None
    url: str | None = None
    contract: int | None = None
    max_schema: int | None = None
    cause: str = ""
    command: str = ""
    last_push: PushRecord | None = None
    quarantine_lines: int | None = None
    unrecorded_decisions: int | None = None

    @property
    def ok(self) -> bool:
        """Whether the endpoint answered, or no endpoint is set."""
        return self.state in (REACHABLE, NOT_CONFIGURED)

    def value(self) -> dict[str, Any]:
        """The status as the JSON of the command holds it."""
        push = None if self.last_push is None else self.last_push.model_dump(mode="json")
        return {**asdict(self), "last_push": push}


def configure_command() -> str:
    """The line that sets the URL of the endpoint, with the domain of `k8s.domain`."""
    domain = load_settings().k8s.domain or _NO_DOMAIN
    return f"devops config set roadmap.brain.url https://brain.{domain}/brain/mcp"


def _gate_rule_file() -> str | None:
    """The file whose private rules the gate reads. A file that gives no rule is none."""
    path = private_rule_file(load_settings())
    _, has_rules = load_private_rules(path)
    return str(path) if has_rules else None


def unrecorded_decisions(rows: Sequence[Mapping[str, str]]) -> int | None:
    """The number of active decision entries in the ids of the client with no `recorded_in`; None
    when a row does not tell it."""
    if any(row["recorded"] not in ("yes", "no") for row in rows):
        return None
    claims = [row for row in rows if (row["kind"], row["state"]) == ("decision", "active")]
    return sum(1 for row in claims if row["recorded"] == "no")


def _unrecorded_decisions(repo: str) -> int | None:
    """The number for `repo`; None also when the endpoint gives no list."""
    try:
        return unrecorded_decisions(own_brain_ids(repo)["ids"])
    except BrainEndpointError:
        return None


def brain_status(repo: str) -> BrainStatus:
    """The status of the endpoint for a session of `repo`. With no URL it sends no request."""
    rules = (find_gitleaks_domain_config() is not None, _gate_rule_file())
    url = endpoint_url()
    if url is None:
        return BrainStatus(NOT_CONFIGURED, *rules, command=configure_command())
    try:
        arguments = {"repo": repo, "limit": 1, "fields": "identifier"}
        answer = ask_brain("brain_list", arguments, now=True)
    except BrainEndpointError as exc:
        return BrainStatus(
            exc.outcome,
            *rules,
            url=url,
            cause=str(exc),
            last_push=last_push(repo),
            quarantine_lines=quarantine_lines(),
        )
    return BrainStatus(
        REACHABLE,
        *rules,
        url=url,
        contract=answer.contract,
        max_schema=answer.max_schema,
        last_push=last_push(repo),
        quarantine_lines=quarantine_lines(),
        unrecorded_decisions=_unrecorded_decisions(repo),
    )


__all__ = [
    "NOT_CONFIGURED",
    "REACHABLE",
    "RECORD_ROUTINE",
    "BrainStatus",
    "brain_status",
    "configure_command",
    "unrecorded_decisions",
]
