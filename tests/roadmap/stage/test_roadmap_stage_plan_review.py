"""The check of a plan in the agent phase of the stage Job (#12055, #12087).

After the stage agent ends, the phase runs the premise run, the search and the confirm run of
`review_confirm` on the plan. The stage agent gets the confirmed defects one time, before `publish`
reads the plan.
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
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.clone_git import git
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.stage.stage_job import StageJobExit
from devops_cli.roadmap.stage.stage_job_phases import (
    StageEnd,
    StageOutcome,
    prepare_stage_job,
    publish_stage_job,
    run_stage_agent,
)
from tests.support.fakes.github import GitHubApiFake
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
NO_FAILURE = "The job reads the whole thread, so it drops no comment."
HOLDS = {**DEFECT, "holds": True, "effect": "", "blocking": False}
VERDICT = "**Premise verdict:**"
NO_VERDICT = MESSAGES.roadmap.stage_plan_no_verdict
_ALERT_BODY = (
    "### Incident Trigger (warning_alert)\n\n"
    "Warning alert `KubePodNotReady` active for 23 min (>= 15 min).\n\n"
    "Labels: {'alertname': 'KubePodNotReady', 'severity': 'warning'}\n\n"
    "<!-- devops-incident-class -->\n"
    "<!-- devops-incident-class: warning:KubePodNotReady:ns=argo-workflows -->"
)


def _search(*claims: dict[str, Any]) -> str:
    """The reply of the search, with claims that hold up to the least number."""
    filled = [*claims, *[HOLDS] * (6 - len(claims))]
    return json.dumps({"claims": filled, "verdict": "needs_fix", "reason": "Read."})


def _premise(occurs: str = "yes") -> str:
    """The reply of the premise run."""
    place = "src/devops_cli/sample.py:2"
    return json.dumps(
        {
            "entry": "The job `comment` with a thread of two comments.",
            "started_by": ".github/workflows/comment.yml:7",
            "path": [{"place": place, "does": "It keeps each comment."}],
            "inputs": [
                {
                    "value": "The last comment.",
                    "made_at": place,
                    "gives": "Each comment of the thread.",
                    "made": occurs == "yes",
                }
            ],
            "occurs": occurs,
            "decides": place,
            "reason": NO_FAILURE,
        }
    )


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
    store: InMemoryRoadmapStore
    item: int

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
    item = seed_stageable(store)
    folders = RunFolders(tmp_path / "run").make()
    prepared = prepare_stage_job(
        store,
        folders,
        repo=STAGE_REPO,
        item=item,
        source=stage_repo.clone,
        now=datetime.now(UTC),
    )
    assert prepared is None
    design = folders.work / CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME / DESIGN
    proposal = design.with_name("proposal.md")

    def decide(verdict: str) -> None:
        proposal.write_text(f"# Proposal\n\n## Feasibility\n\n{verdict}\n", encoding="utf-8")

    def run(
        *read: Any,
        plans: tuple[str, ...] = ("First.", "Second."),
        author: tuple[Any, ...] = (say("done"),),
        left: timedelta | None = None,
        premise: str | None = "holds",
        occurs: str = "yes",
        repaired_premise: str | None = None,
        body: str | None = None,
    ) -> _Run:
        decide("The code holds the fault." if premise is None else f"{VERDICT} {premise}")
        if body is not None:
            _change_input(folders, body=body)
        if left is not None:
            _change_input(folders, deadline=(datetime.now(UTC) + left).isoformat())

        def write(text: str) -> Callable[[], None]:
            return lambda: _write(design, text)

        effects = {number: write(text) for number, text in enumerate(plans, start=1)}
        if repaired_premise is not None:
            effects[2] = lambda: decide(f"{VERDICT} {repaired_premise}")
        script, reader = (
            ModelScript(*author, effects=effects),
            Script(_premise(occurs), *read),
        )
        monkeypatch.setattr(factory, "_client_override", reader.model())
        fail_the_github_lookup(monkeypatch)
        outcome = run_stage_agent(folders, model=script.model())
        assert outcome is not None
        return _Run(folders, script, reader, outcome, store, item)

    return run


def _change_input(folders: RunFolders, **values: str) -> None:
    source = folders.work / CONST_ROADMAP_PHASE_INPUT_FILE
    data = json.loads(source.read_text(encoding="utf-8"))
    source.write_text(json.dumps({**data, **values}), encoding="utf-8")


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
    assert len(run.reader.seen) == 3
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

    for first_request in (run.reader.seen[0], run.reader.seen[1]):
        assert "First." in _text(first_request)
        assert "drops the last comment of a thread" in _text(first_request)
    assert "First." in str(run.reader.seen[2][-1])
    assert "No file" not in str(run.reader.seen[3][-1])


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


def test_a_plan_whose_failure_cannot_occur_returns_the_item_with_no_plan_pull_request(
    phase: Phase, capsys: pytest.CaptureFixture[str], github_api: GitHubApiFake
) -> None:
    """The code of #11864 was complete before a person found that no real run reached the failure
    of #11854 (#12087)."""
    run = phase(_search(), _confirm(), occurs="no", repaired_premise=f"false. {NO_FAILURE}")

    task = _text(run.author.seen[1]).removeprefix(_text(run.author.seen[0]))
    assert NO_FAILURE in task
    assert _result(capsys) == "repaired defects=1"

    ended = publish_stage_job(
        run.store, run.folders, repo=STAGE_REPO, item=run.item, now=datetime.now(UTC)
    )

    item = run.store.item(run.item)
    assert item is not None
    comments = "\n".join(comment.body for comment in run.store.comments_on(run.item))
    assert (ended.exit_code, item.status) == (StageJobExit.RESULT, "New")
    assert NO_FAILURE in comments
    assert [
        r.url.path for r in github_api.sent if r.method == "POST" and "pulls" in r.url.path
    ] == []


@pytest.mark.parametrize("occurs", ["yes", "not_a_failure", "unknown"])
def test_only_a_failure_that_cannot_occur_is_a_defect_of_the_premise(
    phase: Phase, capsys: pytest.CaptureFixture[str], occurs: str
) -> None:
    run = phase(_search(), occurs=occurs)

    assert (len(run.reader.seen), len(run.author.seen)) == (2, 1)
    assert _result(capsys) == "clean defects=0"


def test_a_premise_that_the_confirm_run_finds_true_gets_no_repair(
    phase: Phase, capsys: pytest.CaptureFixture[str]
) -> None:
    run = phase(_search(), _confirm("false", "none"), occurs="no")

    assert "This does not hold: The failure of the issue occurs in a real run." in _text(
        run.reader.seen[2]
    )
    assert len(run.author.seen) == 1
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

    assert "No file" not in str(run.reader.seen[2][-1])
    assert "An edit of the agent." not in str(run.reader.seen[2][-1])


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
    assert " model_calls=4 " in capsys.readouterr().out


def test_a_committed_plan_file_that_an_ignore_rule_matches_stays_in_the_patch(
    phase: Phase, tmp_path: Path
) -> None:
    clone = tmp_path / "run" / "work" / CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME
    (clone / ".git" / "info" / "exclude").write_text("tasks.md\n", encoding="utf-8")
    (clone / ROOT / "tasks.md").write_text("# Tasks\n\nAn ignored file.\n", encoding="utf-8")
    git(clone, "add", "-f", f"{ROOT}/tasks.md", operation="test")

    run = phase(_search())

    assert "An ignored file." in run.patch


@pytest.mark.parametrize("premise", [None, "partly"], ids=["no-line", "other-value"])
def test_the_agent_repairs_the_verdict_line_that_publish_refuses(
    phase: Phase, capsys: pytest.CaptureFixture[str], premise: str | None
) -> None:
    """The reviewer finds no defect, and the agent still gets the finding one time (#12176)."""
    run = phase(_search(), premise=premise)

    assert "Second." in run.patch
    assert len(run.author.seen) == 2
    assert NO_VERDICT in _text(run.author.seen[1])
    assert _result(capsys) == "repaired defects=1"


def test_one_repair_holds_the_findings_of_the_text_and_the_defects_of_the_reviewer(
    phase: Phase, capsys: pytest.CaptureFixture[str]
) -> None:
    run = phase(_search(DEFECT), _confirm(), premise=None)

    assert len(run.author.seen) == 2
    assert NO_VERDICT in _text(run.author.seen[1])
    assert EFFECT in _text(run.author.seen[1])
    assert _result(capsys) == "repaired defects=2"


def test_a_reviewer_that_fails_does_not_hide_the_findings_of_the_text(
    phase: Phase, capsys: pytest.CaptureFixture[str]
) -> None:
    run = phase(ModelHTTPError(400, "test-model", body="refused"), premise=None)

    assert run.outcome.end is StageEnd.ENDED
    assert NO_VERDICT in _text(run.author.seen[1])
    assert "Second." in run.patch
    assert _result(capsys) == "failed (AIClientError), repaired defects=1"


def test_the_agent_gets_the_findings_of_a_sample_and_of_a_cause(phase: Phase) -> None:
    """The checks that `publish` makes of the text of the plan need no request."""
    parse = "The code parses the JSON of `kubectl get pods -o json`."

    run = phase(_search(), plans=(parse, "Second."), body=_ALERT_BODY)

    repair = _text(run.author.seen[1])
    assert MESSAGES.roadmap.stage_plan_no_cause.format(alert="KubePodNotReady") in repair
    assert (
        MESSAGES.roadmap.stage_plan_sample_missing.format(command="kubectl get pods -o json")
        in repair
    )


def test_the_agent_removes_the_text_like_a_secret_that_publish_refuses(
    phase: Phase, capsys: pytest.CaptureFixture[str]
) -> None:
    """The plan of #12161 held an example URL with a password, and `publish` refused it."""
    password = "pass,word9"
    example = f"Read postgres://reader:{password}@db.example.com/app first."

    run = phase(_search(), plans=(example, "Second."))

    assert "Second." in run.patch
    assert password not in run.patch
    task = _text(run.author.seen[1]).removeprefix(_text(run.author.seen[0]))
    assert f"in {DESIGN}:3" in task
    assert password not in task
    assert _result(capsys) == "repaired defects=1"


@pytest.mark.parametrize(
    ("author", "kept", "end"),
    [
        ((say("done"), ModelHTTPError(402, "test-model")), "Second.", StageEnd.ENDED),
        (
            (
                say("done"),
                tool_call("write_file", path=DESIGN, content="# Design\n\nThird.\n"),
                say("done"),
            ),
            "Third.",
            StageEnd.UNVERIFIED,
        ),
    ],
    ids=["model-error", "no-check"],
)
def test_a_repair_that_stops_after_it_removes_a_finding_hands_over_its_edits(
    phase: Phase,
    capsys: pytest.CaptureFixture[str],
    author: tuple[Any, ...],
    kept: str,
    end: StageEnd,
) -> None:
    """`publish` refuses the checked plan in each case, so the fallback to it helps no one."""
    password = "pass,word9"
    example = f"Read postgres://reader:{password}@db.example.com/app first."

    run = phase(_search(DEFECT), _confirm(), plans=(example, "Second."), author=author)

    assert run.outcome.end is end
    assert kept in run.patch
    assert password not in run.patch
    assert _result(capsys).startswith("repair_")
