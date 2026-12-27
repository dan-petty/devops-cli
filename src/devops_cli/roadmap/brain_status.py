"""What `devops brain status` tells of the brain endpoint of a workstation (#11657).

`brain_status` asks the endpoint for the identifier of one row of `brain_list`, because only the
answer of a tool carries the contract and the highest record schema of the server. It drops the row,
so the status needs no visibility check. The call also goes out while the
breaker is open: a person asks after a repair. Its outcome sets the breaker as that of each other
call does, so the next read goes out at once when the endpoint answers again.

No field holds the token. `cause` is the text of the client error, which names no secret.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Final

from devops_cli.config.settings import load_settings
from devops_cli.exceptions.roadmap import BrainEndpointError
from devops_cli.roadmap.brain_client import ask_brain, endpoint_url
from devops_cli.roadmap.brain_gate import load_private_rules, private_rule_file
from devops_cli.security.gitleaks import find_gitleaks_domain_config

REACHABLE: Final = "reachable"
NOT_CONFIGURED: Final = "not configured"
# The host of the endpoint in the line that a person runs, when the settings name no domain.
_NO_DOMAIN: Final = "<domain>"


@dataclass(frozen=True)
class BrainStatus:
    """The state of the endpoint. `state` is `reachable`, `not configured`, or the outcome of the
    call that failed: `refused`, `unavailable`, `store_unavailable` or `error`. `command` is the
    line that sets the URL. `private_rule_file` tells if the hook `gitleaks-domain` has one, and
    `gate_rule_file` names the file whose rules the gate of a write reads (None for no rule)."""

    state: str
    private_rule_file: bool
    gate_rule_file: str | None
    url: str | None = None
    contract: int | None = None
    max_schema: int | None = None
    cause: str = ""
    command: str = ""

    @property
    def ok(self) -> bool:
        """Whether the endpoint answered, or no endpoint is set."""
        return self.state in (REACHABLE, NOT_CONFIGURED)

    def value(self) -> dict[str, Any]:
        """The status as the JSON of the command holds it."""
        return asdict(self)


def configure_command() -> str:
    """The line that sets the URL of the endpoint, with the domain of `k8s.domain`."""
    domain = load_settings().k8s.domain or _NO_DOMAIN
    return f"devops config set roadmap.brain.url https://brain.{domain}/brain/mcp"


def _gate_rule_file() -> str | None:
    """The file whose private rules the gate reads. A file that gives no rule is none."""
    path = private_rule_file(load_settings())
    _, has_rules = load_private_rules(path)
    return str(path) if has_rules else None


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
        return BrainStatus(exc.outcome, *rules, url=url, cause=str(exc))
    return BrainStatus(
        REACHABLE, *rules, url=url, contract=answer.contract, max_schema=answer.max_schema
    )


__all__ = ["NOT_CONFIGURED", "REACHABLE", "BrainStatus", "brain_status", "configure_command"]
