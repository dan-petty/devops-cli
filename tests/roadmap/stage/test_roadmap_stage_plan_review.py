"""The check of a plan in the agent phase of the stage Job (#12055).

After the stage agent ends, the phase runs the search and the confirm run of the step `review` on
the plan. The stage agent gets the confirmed defects one time, before `publish` reads the plan.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage

from devops_cli.ai.client import factory
from devops_cli.config.constants import (
    CONST_ROADMAP_PHASE_INPUT_FILE,
    CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME,
    CONST_ROADMAP_STAGE_PLAN_PATCH_FILE,
)
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.roadmap.clone_git import git
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.stage.stage_job_phases import (
    StageEnd,
    StageOutcome,
    prepare_stage_job,
    run_stage_agent,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.github_identity import fail_the_github_lookup
from tests.support.model_script import ModelScript, say, tool_call
from tests.support.roadmap_stage import STAGE_REPO, StageRepo, seed_stageable
from tests.support.scripted_model import Script, call

pytestmark = [
    pytest.mark.usefixtures("keyring_store", "stage_pre_commit", "github_api"),
    pytest.mark.live("git"),
]

ROOT = "openspec/changes/1-the-job-drops-a-comment"
DESIGN = f"{ROOT}/design.md"
EFFECT = "The caller then drops the last comment."
DEFECT = {
    "claim": "Each caller of keep passes the whole thread.",
    "place": "src/devops_cli/sample.py:2",
    "holds": False,
    "effect": EFFECT,
    "blocking": True,
}
HOLDS = {**DEFECT, "holds": True, "effect": "", "blocking": False}


def _search(*claims: dict[str, Any]) -> str:
    """The reply of the search, with claims that hold up to the least number."""
    filled = [*claims, *[HOLDS] * (6 - len(claims))]
    return json.dumps({"claims": filled, "verdict": "needs_fix", "reason": "Read."})


def _confirm(fact: str = "true", severity: str = "blocking") -> str:
    answer = {"id": "s1", "place": DEFECT["place"], "fact": fact, "severity": severity}
    return json.dumps({"checked": [{**answer, "why": "The file says so."}]})


@dataclass
class _Run:
    """One agent phase: the stage agent `author` and the model of the check `reader`."""

    folders: RunFolders
    author: ModelScript
    reader: Script
    outcome: StageOutcome

    @property
    def patch(self) -> str:
        path = self.folders.out / CONST_ROADMAP_STAGE_PLAN_PATCH_FILE
        return path.read_text(encoding="utf-8")


type Phase = Callable[..., _Run]


@pytest.fixture
def phase(stage_repo: StageRepo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Phase:
    """Run `prepare` and the agent phase. The author writes `plans` one after the other, each
    before the end of one of its runs."""
    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    folders = RunFolders(tmp_path / "run").make()
    prepared = prepare_stage_job(
        store,
        folders,
        repo=STAGE_REPO,
        item=seed_stageable(store),
        source=stage_repo.clone,
        now=datetime.now(UTC),
    )
    assert prepared is None
    design = folders.work / CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME / DESIGN
    proposal = design.with_name("proposal.md")

    def run(
        *read: Any,
        plans: tuple[str, ...] = ("First.", "Second."),
        author: tuple[Any, ...] = (say("done"),),
        left: timedelta | None = None,
        premise: str = "holds",
    ) -> _Run:
        proposal.write_text(
            f"# Proposal\n\n## Feasibility\n\n**Premise verdict:** {premise}\n", encoding="utf-8"
        )
        if left is not None:
            source = folders.work / CONST_ROADMAP_PHASE_INPUT_FILE
            data = json.loads(source.read_text(encoding="utf-8"))
            data["deadline"] = (datetime.now(UTC) + left).isoformat()
            source.write_text(json.dumps(data), encoding="utf-8")

        def write(text: str) -> Callable[[], None]:
            return lambda: _write(design, text)

        effects = {number: write(text) for number, text in enumerate(plans, start=1)}
        script, reader = ModelScript(*author, effects=effects), Script(*read)
        monkeypatch.setattr(factory, "_client_override", reader.model())
        fail_the_github_lookup(monkeypatch)
        outcome = run_stage_agent(folders, model=script.model())
        assert outcome is not None
        return _Run(folders, script, reader, outcome)

    return run


def _write(path: Path, text: str) -> None:
    path.write_text(f"# Design\n\n{text}\n", encoding="utf-8")


def _text(messages: list[ModelMessage]) -> str:
    return "\n".join(str(getattr(part, "content", "")) for m in messages for part in m.parts)


def _result(capsys: pytest.CaptureFixture[str]) -> str:
    """The one line of the log about the check."""
    output = capsys.readouterr()
    lines = [x for x in (output.out + output.err).splitlines() if "check of the plan ended" in x]
    assert len(lines) == 1
    return lines[0].partition("result=")[2].partition(" model_calls=")[0]


def test_the_agent_gets_the_confirmed_defects_once_and_publish_gets_the_repaired_plan(
    phase: Phase, capsys: pytest.CaptureFixture[str]
) -> None:
    run = phase(_search(DEFECT), _confirm())

    assert "Second." in run.patch
    assert "First." not in run.patch
    assert len(run.author.seen) == 2
    assert EFFECT not in _text(run.author.seen[0])
    assert EFFECT in _text(run.author.seen[1])
    assert len(run.reader.seen) == 2
    assert _result(capsys) == "repaired defects=1"


def test_the_repair_goes_on_with_the_messages_of_the_first_run_and_the_outcome_counts_both(
    phase: Phase,
) -> None:
    run = phase(_search(DEFECT), _confirm())

    first, second = run.author.seen
    assert _text(second).startswith(_text(first))
    assert (run.outcome.end, run.outcome.requests) == (StageEnd.ENDED, 2)


def test_the_check_reads_the_plan_and_the_files_of_the_base(phase: Phase) -> None:
    run = phase(call("read_file", path=DESIGN), call("read_file", path="AGENTS.md"), _search())

    assert "First." in _text(run.reader.seen[0])
    assert "drops the last comment of a thread" in _text(run.reader.seen[0])
    assert "First." in str(run.reader.seen[1][-1])
    assert "No file" not in str(run.reader.seen[2][-1])


@pytest.mark.parametrize(
    "read",
    [
        (_search(),),
        (_search(DEFECT), _confirm("false", "none")),
        (_search(DEFECT), _confirm("true", "minor")),
    ],
    ids=["no-defect", "false-defect", "small-defect"],
)
def test_a_plan_with_no_confirmed_defect_gets_no_repair(
    phase: Phase, capsys: pytest.CaptureFixture[str], read: tuple[str, ...]
) -> None:
    run = phase(*read)

    assert len(run.author.seen) == 1
    assert "First." in run.patch
    assert _result(capsys) == "clean defects=0"


def test_a_check_that_fails_does_not_hold_the_plan_back(
    phase: Phase, capsys: pytest.CaptureFixture[str]
) -> None:
    run = phase(ModelHTTPError(400, "test-model", body="refused"))

    assert (run.outcome.end, len(run.author.seen)) == (StageEnd.ENDED, 1)
    assert "First." in run.patch
    assert _result(capsys).startswith("failed (")


def test_a_repair_that_stops_hands_over_the_checked_plan(
    phase: Phase, capsys: pytest.CaptureFixture[str]
) -> None:
    run = phase(
        _search(DEFECT), _confirm(), author=(say("done"), ModelHTTPError(402, "test-model"))
    )

    assert run.outcome.end is StageEnd.ENDED
    assert "First." in run.patch
    assert "Second." not in run.patch
    assert _result(capsys) == "repair_failed (ModelHTTPError) defects=1"


def test_a_repair_that_does_not_check_its_edits_hands_over_the_checked_plan(
    phase: Phase, capsys: pytest.CaptureFixture[str]
) -> None:
    edit = tool_call("write_file", path=DESIGN, content="# Design\n\nThird.\n")

    run = phase(
        _search(DEFECT), _confirm(), plans=("First.",), author=(say("done"), edit, say("done"))
    )

    assert "First." in run.patch
    assert "Third." not in run.patch
    assert _result(capsys) == "repair_unverified defects=1"


def test_a_plan_that_finds_the_premise_false_has_no_check(
    phase: Phase, capsys: pytest.CaptureFixture[str]
) -> None:
    run = phase(_search(), plans=("First.",), premise="false")

    assert run.reader.seen == []
    assert _result(capsys) == "no_check defects=0"


def test_a_run_with_too_little_time_left_has_no_check(
    phase: Phase, capsys: pytest.CaptureFixture[str]
) -> None:
    run = phase(_search(DEFECT), _confirm(), left=timedelta(minutes=20))

    assert (run.reader.seen, len(run.author.seen)) == ([], 1)
    assert "First." in run.patch
    assert _result(capsys) == "no_time defects=0"


def test_the_check_reads_no_edit_of_the_agent_outside_the_change_folder(
    phase: Phase, tmp_path: Path
) -> None:
    clone = tmp_path / "run" / "work" / CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME
    (clone / "AGENTS.md").write_text("An edit of the agent.\n", encoding="utf-8")
    git(clone, "add", "AGENTS.md", operation="test")

    run = phase(call("read_file", path="AGENTS.md"), _search())

    assert "No file" not in str(run.reader.seen[1][-1])
    assert "An edit of the agent." not in str(run.reader.seen[1][-1])


def test_a_repair_that_changes_nothing_keeps_the_plan_and_the_end_of_the_first_run(
    phase: Phase, capsys: pytest.CaptureFixture[str]
) -> None:
    edit = tool_call("write_file", path=DESIGN, content="# Design\n\nThird.\n")

    run = phase(
        _search(DEFECT),
        _confirm(),
        plans=(),
        author=(edit, say("done")),
    )

    assert run.outcome.end is StageEnd.UNVERIFIED
    assert "Third." in run.patch
    assert _result(capsys) == "kept defects=1"


def test_the_outcome_counts_the_agent_alone_and_the_log_counts_the_check(
    phase: Phase, capsys: pytest.CaptureFixture[str]
) -> None:
    run = phase(call("read_file", path=DESIGN), _search(DEFECT), _confirm())

    assert (run.outcome.requests, run.outcome.models) == (2, 1)
    assert " model_calls=3 " in capsys.readouterr().out


def test_a_committed_plan_file_that_an_ignore_rule_matches_stays_in_the_patch(
    phase: Phase, tmp_path: Path
) -> None:
    clone = tmp_path / "run" / "work" / CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME
    (clone / ".git" / "info" / "exclude").write_text("tasks.md\n", encoding="utf-8")
    (clone / ROOT / "tasks.md").write_text("# Tasks\n\nAn ignored file.\n", encoding="utf-8")
    git(clone, "add", "-f", f"{ROOT}/tasks.md", operation="test")

    run = phase(_search())

    assert "An ignored file." in run.patch
