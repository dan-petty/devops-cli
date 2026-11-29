"""The trace gate reads every planner run of the item, not the last run alone (#4257)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from devops_cli.roadmap.agent_run import RunTrace, ToolCallRecord
from devops_cli.roadmap.stage.stage import StageTarget, _Planner
from devops_cli.roadmap.stage.stage_change import StageProposal
from devops_cli.roadmap.stage.stage_paths import StagedTree
from devops_cli.roadmap.stage.stage_request import StageRequest
from devops_cli.roadmap.stage.stage_specs import BaseSpec
from devops_cli.roadmap.stage.stage_toolbox import ToolboxClient
from devops_cli.roadmap.stores.store import Item
from tests.support.builders import make_stage_proposal

if TYPE_CHECKING:
    from tests.support.roadmap_stage import StageRepo

# The job rows of a plan run and a review run, as the metrics of the stage job name them.
PLAN_ROW = "stage"
REVIEW_ROW = "stage_verify"
PATH = "src/devops_cli/roadmap/agent_run.py"
SECURITY = "Answers what crosses a trust boundary, what a person must confirm, and what fails."


def _read(path: str, row: str = PLAN_ROW) -> RunTrace:
    return RunTrace(tool_calls=[ToolCallRecord("read_file", json.dumps({"path": path}))], row=row)


class _ScriptedToolbox(ToolboxClient):
    """A toolbox client whose runs are scripted: each call returns the next reply and adds the next
    trace to the shared list, as `ToolboxClient.chat_structured` does."""

    def __init__(self, script: Sequence[tuple[StageProposal, RunTrace]]) -> None:
        self._script = list(script)
        self.traces: list[RunTrace] = []

    def chat_structured(
        self, system: str, prompt: str, schema: type[Any], *, max_retries: int
    ) -> Any:
        proposal, trace = self._script.pop(0)
        self.traces.append(trace)
        return proposal


def _planner(client: ToolboxClient, source: Path) -> _Planner:
    """A planner on the checkout `source`, which holds the file `src/devops_cli/sample.py` of its
    tree: the plan check measures the groups on it (#4725)."""
    specs = {"comment-thread": BaseSpec(purpose="Defines thread comments.", requirements=())}
    return _Planner(
        client=client,
        source=source,
        sha="",
        specs=specs,
        tree=StagedTree(["src/devops_cli/sample.py", PATH]),
        budget=20000,
        window=100000,
        tool=None,
    )


def _target_and_request() -> tuple[StageTarget, StageRequest]:
    item = Item(number=1, title="feat: sample", url="https://example.com/1", body="")
    request = StageRequest(
        number=1,
        title="feat: sample",
        body="",
        context="",
        capabilities=["comment-thread"],
        budget=20000,
    )
    return StageTarget(item, "feat", "sample"), request


def _plan(*, security: str) -> StageProposal:
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(
            update={
                "implementation": "Store the credential in the keyring from `src/devops_cli/sample.py`"
            }
        )
    )
    return make_stage_proposal(
        groups=[group],
        security=security,
        feasibility=[f"The run read `{PATH}` to confirm the facts."],
    )


def test_a_claim_of_the_first_run_holds_after_the_return(stage_repo: StageRepo) -> None:
    # The first run read the path and its reply was refused for the missing security text. The
    # second run, which makes the corrected reply, reads nothing (#4257).
    client = _ScriptedToolbox(
        [(_plan(security=""), _read(PATH)), (_plan(security=SECURITY), RunTrace(row=PLAN_ROW))]
    )
    target, request = _target_and_request()

    change = _planner(client, stage_repo.clone)._gated(target, request)

    assert change.proposal.security == SECURITY


def test_the_facts_hold_the_calls_of_every_planner_run(stage_repo: StageRepo) -> None:
    client = _ScriptedToolbox([])
    client.traces = [_read(PATH), RunTrace(row=PLAN_ROW)]

    facts = _planner(client, stage_repo.clone)._trace_facts()

    assert facts is not None
    assert facts.paths == {PATH}
    assert facts.tools == {"read_file"}


def test_a_read_of_the_review_supports_no_claim_of_the_planner(stage_repo: StageRepo) -> None:
    client = _ScriptedToolbox([])
    client.traces = [RunTrace(row=PLAN_ROW), _read(PATH, row=REVIEW_ROW)]

    facts = _planner(client, stage_repo.clone)._trace_facts()

    assert facts is not None
    assert facts.paths == frozenset()
    assert facts.tools == frozenset()


def test_stage_comment_groups_tool_calls_by_run_index_and_row(stage_repo: StageRepo) -> None:
    """Gate retry and review produce sequential run indexes and separate run groups in `_run_report` (#5460)."""
    from devops_cli.roadmap.stage.stage import _run_report

    client = _ScriptedToolbox(
        [
            (_plan(security=""), _read(PATH)),
            (_plan(security=SECURITY), _read("src/devops_cli/sample.py")),
        ]
    )
    target, request = _target_and_request()
    change = _planner(client, stage_repo.clone)._gated(target, request)
    plan_1 = RunTrace(
        tool_calls=[ToolCallRecord("read_file", '{"path": "a.py"}')],
        requests=1,
        row="plan",
    )
    plan_2 = RunTrace(
        tool_calls=[ToolCallRecord("read_file", '{"path": "b.py"}')],
        requests=1,
        row="plan",
    )
    review_trace = RunTrace(
        tool_calls=[ToolCallRecord("grep", '{"query": "check"}')],
        requests=1,
        row="review",
    )
    combined = RunTrace.combined([plan_1, plan_2, review_trace])
    assert change.trace is not None

    assert [(c.run_index, c.row, c.name) for c in combined.tool_calls] == [
        (1, "plan", "read_file"),
        (2, "plan", "read_file"),
        (3, "review", "grep"),
    ]
    report = _run_report(combined)
    assert "Run 1 (plan):" in report
    assert "Run 2 (plan):" in report
    assert "Run 3 (review):" in report
    run1_part, rest = report.split("Run 2 (plan):", 1)
    run2_part, run3_part = rest.split("Run 3 (review):", 1)
    assert "a.py" in run1_part
    assert "b.py" not in run1_part
    assert "grep" not in run1_part
    assert "b.py" in run2_part
    assert "a.py" not in run2_part
    assert "grep" not in run2_part
    assert "grep" in run3_part
    assert "a.py" not in run3_part
    assert "b.py" not in run3_part
