"""The request of the stage planner: a typed model that the gates read (#4046).

One `StageRequest` holds what the model reads about an item and what the gates need to judge the
reply. `for_model` gives the JSON the model gets, with no gate-only field. `gate_arguments` gives
the arguments of `check_proposal` and `check_gates`, so a gate runs again from a kept request and a
tree, with no planner object.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final

from pydantic import BaseModel, ConfigDict, Field

from devops_cli.roadmap.stage.stage_overlap import Overlap
from devops_cli.roadmap.toolchains import DEVOPS_CLI_PRESET, ToolchainPreset

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Mapping, Sequence

    from devops_cli.roadmap.agent_run import TraceFacts
    from devops_cli.roadmap.stage.stage_paths import StagedTree
    from devops_cli.roadmap.stage.stage_registry import RegistryCount

# The fields that the model never gets: the inputs of the gates, and the names of the comments that
# the request holds whole, which the comment of a staged item names (#6167).
GATE_ONLY_FIELDS: Final[frozenset[str]] = frozenset(
    {"issue_body", "probe_lines", "overlap_pulls", "creators", "comment_names"}
)


class StageRequest(BaseModel):
    """The request for one item. The fields up to `probes` are the JSON that the model reads, in
    key order. A field that is `None` is absent from that JSON. The last fields are the inputs of
    the gates and the names of the comments that the request holds whole."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    number: int
    title: str
    # The body, cut to the token limit of the request.
    body: str
    # The comments of the item, oldest first: the newest whole, the older ones listed
    # (`item_comments.RequestForm`, #6167).
    comments: dict[str, Any] | None = None
    context: str
    capabilities: list[Any]
    budget: int
    # The documents check of the toolchain of the repository, absent when it declares none (#7985).
    documents_check: str | None = None
    rejected_plan: str | None = None
    # The open pull requests that change a cited path, as the model reads them.
    overlaps: list[dict[str, Any]] | None = None
    metric_senders: dict[str, list[str]] | None = None
    # The issues that the body declares as dependencies, each with its number and, when the store
    # holds the issue, its title (#4008).
    issue_dependencies: list[dict[str, Any]] | None = None
    # The text of the premise probe.
    probes: str | None = None
    # The whole body of the issue: the criteria gate reads each criterion in it.
    issue_body: str = ""
    # The lines of the premise probe, for the quote rule of `feasibility` (#3200).
    probe_lines: tuple[str, ...] = ()
    # The same open pull requests as `overlaps`, as objects: the dependencies gate reads them.
    overlap_pulls: tuple[Overlap, ...] = ()
    # The paths that the plans of open items create, each with its item (#3418).
    creators: dict[str, int] = Field(default_factory=dict)
    # The page, else the number, author and time, of each comment that `comments` holds whole.
    comment_names: tuple[str, ...] = ()

    def for_model(self) -> dict[str, Any]:
        """The JSON that the model reads: no gate-only field, and no key that is `None`."""
        sent = self.model_dump(exclude=set(GATE_ONLY_FIELDS))
        return {key: value for key, value in sent.items() if value is not None}


def gate_arguments(
    request: StageRequest,
    tree: StagedTree,
    *,
    known: Collection[str],
    requirements: Mapping[str, Collection[str]] | None = None,
    requirement_texts: Mapping[str, Mapping[str, str]] | None = None,
    base_scenarios: Mapping[str, Collection[str]] | None = None,
    search_evidence: Mapping[str, Sequence[str]] | None = None,
    read_text: Callable[[str], str | None] | None = None,
    registry: Sequence[RegistryCount] | None = None,
    constants: Mapping[str, int] | None = None,
    references: Sequence[str] = (),
    models: Mapping[str, tuple[str, Sequence[str]]] | None = None,
    classes: Mapping[str, str] | None = None,
    manifest_references: Mapping[str, Sequence[str]] | None = None,
    module_tests: Mapping[str, Sequence[str]] | None = None,
    trace: TraceFacts | None = None,
    judged: Collection[str] = (),
    pyproject_diff: str = "",
    base_pyproject: str = "",
    preset: ToolchainPreset = DEVOPS_CLI_PRESET,
) -> dict[str, Any]:
    """The keyword arguments of `check_proposal` and `check_gates` after the proposal. The request
    gives the inputs that the item fixes; the other inputs depend on the commit and on the
    proposal, so the caller gives them."""
    return {
        "known": known,
        "tree": tree,
        "requirements": requirements,
        "requirement_texts": requirement_texts,
        "base_scenarios": base_scenarios,
        "issue_body": request.issue_body,
        "probes": request.probe_lines,
        "overlaps": request.overlap_pulls,
        "search_evidence": search_evidence,
        "plan_creates": request.creators,
        "read_text": read_text,
        "registry": registry,
        "constants": constants,
        "references": references,
        "models": models,
        "classes": classes,
        "manifest_references": manifest_references,
        "module_tests": module_tests,
        "trace": trace,
        "judged": judged,
        "pyproject_diff": pyproject_diff,
        "base_pyproject": base_pyproject,
        "preset": preset,
    }
