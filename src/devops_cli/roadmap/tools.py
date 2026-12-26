"""The one registry of the tools of every MCP job role (#3244).

The MCP role servers choose the read-only tools of a model that works on the project. `TOOLS` names
each tool once, with its one-line purpose, its read-only flag and the holders that name it. A holder
is one MCP job role: `planning`, `implementation` and `review`. `tool_names` gives the names of
one holder in table order, and `check_tables` reports each name of any table that the registry
lacks. The MCP role tables read their names here, so a name that leaves the table leaves every role,
and a name that joins it joins the roles that its holders name.

The table holds no function: the role tools are generated from the commands of the CLI, so no
single callable exists for each name. The table unifies the names, the purposes and the flags. The
agent of the implement job takes the tools of the harness `Coder` as they are, so the table does not
name them.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Final

from devops_cli.exceptions.validation import ValidationError

HOLDER_PLANNING: Final = "planning"
HOLDER_IMPLEMENTATION: Final = "implementation"
HOLDER_REVIEW: Final = "review"
# The brain role of the brain endpoint (#9693). It is no job role: no job runs on it.
HOLDER_BRAIN: Final = "brain"

# The tables that name tools: the three MCP job roles.
HOLDERS: Final[tuple[str, ...]] = (
    HOLDER_PLANNING,
    HOLDER_IMPLEMENTATION,
    HOLDER_REVIEW,
    HOLDER_BRAIN,
)

_EVERY_JOB_ROLE: Final[frozenset[str]] = frozenset(
    {HOLDER_PLANNING, HOLDER_IMPLEMENTATION, HOLDER_REVIEW}
)
_BRAIN: Final[frozenset[str]] = frozenset({HOLDER_BRAIN})
_PLANNING_AND_REVIEW: Final[frozenset[str]] = frozenset({HOLDER_PLANNING, HOLDER_REVIEW})
_PLANNING: Final[frozenset[str]] = frozenset({HOLDER_PLANNING})
_IMPLEMENTATION: Final[frozenset[str]] = frozenset({HOLDER_IMPLEMENTATION})


@dataclass(frozen=True)
class ToolEntry:
    """One tool of the registry: the one-line purpose, the holders that name the tool, and whether
    it changes anything. `proposal_write` marks a tool that only writes a pending proposal to the
    brain, which the brain role admits although the tool is not read-only. The key of `TOOLS` is the name of the tool. A role endpoint publishes the
    purpose as the description of the tool, so a person and the model of a chat client read it."""

    purpose: str
    holders: frozenset[str]
    read_only: bool
    proposal_write: bool = False


def _proposal(purpose: str) -> ToolEntry:
    """An entry of a tool that writes one pending proposal to the brain and nothing else."""
    return ToolEntry(purpose, _BRAIN, read_only=False, proposal_write=True)


def _read(purpose: str, holders: frozenset[str]) -> ToolEntry:
    """An entry of a tool that changes no file and runs no program."""
    return ToolEntry(purpose, holders, read_only=True)


TOOLS: Final[dict[str, ToolEntry]] = {
    # The reads of GitHub, which every job role holds.
    "gh_issue_list": _read(
        "Lists the issues of the repository on GitHub, with their labels and milestone.",
        _EVERY_JOB_ROLE,
    ),
    "gh_issue_triage": _read(
        "Audits open issues for taxonomy compliance and counts open issues by priority, type and milestone.",
        _EVERY_JOB_ROLE,
    ),
    "gh_issue_view": _read("Shows one issue of the repository on GitHub.", _EVERY_JOB_ROLE),
    "gh_label_list": _read("Lists the labels of the repository on GitHub.", _EVERY_JOB_ROLE),
    "gh_milestones_list": _read(
        "Lists the milestones of the repository on GitHub, with their progress.", _EVERY_JOB_ROLE
    ),
    "gh_pages_status": _read(
        "Shows the state of the GitHub Pages site of the repository.", _EVERY_JOB_ROLE
    ),
    "gh_rate_limit": _read("Shows the rate limit of the GitHub API.", _EVERY_JOB_ROLE),
    "gh_run_list": _read(
        "Lists the recent workflow runs of the repository on GitHub.", _EVERY_JOB_ROLE
    ),
    "gh_run_view": _read(
        "Shows one workflow run of the repository on GitHub, with the logs of a failure.",
        _EVERY_JOB_ROLE,
    ),
    "pr_checks": _read("Shows the state of the CI checks of a pull request.", _EVERY_JOB_ROLE),
    "pr_diff": _read("Shows the diff of a pull request.", _EVERY_JOB_ROLE),
    "pr_list": _read("Lists the pull requests of the repository on GitHub.", _EVERY_JOB_ROLE),
    "pr_threads_list": _read(
        "Lists the review threads of a pull request, with their files and comments.",
        _EVERY_JOB_ROLE,
    ),
    "brain_search": _read(
        "Searches the project brain and gives the ranked entries with their sources.",
        _EVERY_JOB_ROLE | _BRAIN,
    ),
    "brain_show": _read("Shows one brain entry with its sources.", _EVERY_JOB_ROLE | _BRAIN),
    # The rest of the brain role. A job reads the brain through the library, so no job role
    # holds these.
    "brain_list": _read("Lists the durable brain entries that the caller may read.", _BRAIN),
    "brain_digest": _read(
        "Gives the start digest of one harness: the entries of the client from other harnesses.",
        _BRAIN,
    ),
    "brain_add": _proposal("Adds a pending proposal to the project brain."),
    "brain_update": _proposal("Writes a pending proposal that updates a brain entry."),
    "brain_feedback": _proposal(
        "Marks a brain entry as stale or wrong, confirms it, or removes a note that you deleted."
    ),
    # The two security lookups, which planning and review hold.
    "security_intel_network": _read(
        "Looks up the reputation of a network address or a domain.", _PLANNING_AND_REVIEW
    ),
    "security_intel_package": _read(
        "Looks up the advisories of a package in OSV.dev.", _PLANNING_AND_REVIEW
    ),
    # The reads of the cluster, which the planning role holds.
    "argo_cd_applications_list": _read(
        "Lists the applications of Argo CD, with their sync and health state.", _PLANNING
    ),
    "argo_cd_applications_get": _read(
        "Shows the sync and health state of one application of Argo CD, and checks each image "
        "that it pins.",
        _PLANNING,
    ),
    "grafana_dashboards_list": _read("Lists the Grafana dashboards.", _PLANNING),
    "grafana_search": _read("Searches the Grafana dashboards and folders by name.", _PLANNING),
    "k8s_events": _read("Lists the Kubernetes events of one namespace of the cluster.", _PLANNING),
    "k8s_logs": _read("Shows the recent log lines of one pod of the cluster.", _PLANNING),
    "k8s_pods": _read("Lists the pods of a namespace of the cluster.", _PLANNING),
    "k8s_status": _read("Shows the status of the cluster.", _PLANNING),
    # A chat client reads one pull request; a job reads its diff and checks instead (#9769).
    "pr_view": _read("Shows the title, state and body of one pull request.", _PLANNING),
    "prometheus_alerts_list": _read("Lists the active Prometheus alerts that fire.", _PLANNING),
    "prometheus_query": _read("Runs a PromQL query on Prometheus.", _PLANNING),
    "telemetry_status": _read("Shows the state of the telemetry pipeline.", _PLANNING),
    # The one tool that only the implementation role holds.
    "pr_describe": _read(
        "Builds the title and the body of a pull request from an issue.", _IMPLEMENTATION
    ),
}


def tool_names(holder: str) -> tuple[str, ...]:
    """The names of `holder` in table order. A holder that the table does not know raises
    `ValueError`: a misspelt holder must not give a table that reads as empty."""
    if holder not in HOLDERS:
        raise ValidationError(f"Unknown tool holder '{holder}'.")
    return tuple(name for name, entry in TOOLS.items() if holder in entry.holders)


def check_tables(tables: Mapping[str, Iterable[str]]) -> list[str]:
    """One problem for each name of a table that the registry does not hold, with the table and the
    name in the text. An empty list means that every table names only tools of the registry."""
    return [
        f"The table '{table}' names the tool '{name}', which the registry does not hold."
        for table, names in tables.items()
        for name in names
        if name not in TOOLS
    ]


__all__ = [
    "HOLDERS",
    "HOLDER_BRAIN",
    "HOLDER_IMPLEMENTATION",
    "HOLDER_PLANNING",
    "HOLDER_REVIEW",
    "TOOLS",
    "ToolEntry",
    "check_tables",
    "tool_names",
]
