"""The checks of the text of a plan of the stage Job (#10317, #10318, #10321).

`publish` returns an item whose plan finds the premise false, with no pull request. It refuses a
plan that builds on closed or unmerged work, a plan that parses the output of an outside tool with
no sample of its own, and a plan of an alert issue that names no cause. `prepare` gives the agent
the merged changes that name the alert of the issue. The fixtures are the lines of the closed plan
pull requests #10228, #10288, #10290, #10293 and #10298.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.config.constants import CONST_ROADMAP_PHASE_INPUT_FILE
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.stage.stage_job import StageJobExit, StageJobRun
from devops_cli.roadmap.stage.stage_job_phases import (
    StageAgentInput,
    prepare_stage_job,
    publish_stage_job,
    stage_task,
)
from devops_cli.roadmap.stores.store import RefineRecordKey, StageRecordKey
from tests.support.fakes.github import github_json
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_stage import (
    STAGE_REPO,
    VALID_REPORT,
    StageRepo,
    seed_stageable,
    validate_args,
)
from tests.support.roadmap_stage_phases import (
    PHASE_CHANGE,
    PHASE_ROOT,
    hand_over,
    plan_files,
    prepare_run,
)

if TYPE_CHECKING:
    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.openspec import OpenSpecFake

pytestmark = pytest.mark.usefixtures("keyring_store")

BRANCH = "fix/1-the-job-drops-a-comment"
PULLS = f"/repos/{STAGE_REPO}/pulls"
ISSUES = f"/repos/{STAGE_REPO}/issues"
BODY = "The job drops the last comment of a thread."
ALERT_BODY = (
    "### Incident Trigger (warning_alert)\n\n"
    "Warning alert `GitHubSettingsDriftFailed` active for 23 min (>= 15 min).\n\n"
    "Labels: {'alertname': 'GitHubSettingsDriftFailed', 'severity': 'warning'}\n\n"
    "<!-- devops-incident-class -->\n"
    "<!-- devops-incident-class: warning:GitHubSettingsDriftFailed:ns=argo-workflows -->"
)
# The Feasibility section of the plan of #10056 (pull request #10228).
FEASIBILITY_10056 = (
    "## Feasibility\n\n"
    "Confirmed in this checkout with the probes below.\n\n"
    "- **The alert of the issue no longer exists in this tree.** "
    "`git grep -n RoadmapServiceRoundsTicket3d -- k8s/` finds no line. #10066 replaced the four "
    "hand-rendered alerts with `sloth generate` output.\n"
)
# The first head of the plan of #10230 (pull request #10288): #10053 closed as not planned.
DESIGN_10230 = (
    "## Context\n\n"
    "This design assumes the build of #10053 (change `10053-warning-alert-kubepodnotready`) "
    "merged: the watch `_stop_stuck_pod`.\n"
)
# The first head of the plan of #10254 (pull request #10290): #10043 closed as completed.
DESIGN_10254 = (
    "## Risks\n\n"
    "- The warning recurs on each failed run until #10043 is fixed. #10043 tracks the cause and "
    "is not closed by this change.\n"
)
# The first head of the plan of #10289 (pull request #10298): an invented Kilo event.
DESIGN_10289 = (
    "## Context\n\n"
    "The adapter runs `kilo run --auto --pure --format json`. It decodes one JSON object per line "
    'and reads `event["tokens"]`.\n'
)
KILO_EVENT_TEST = "`tests/roadmap/stage/test_roadmap_stage_engine_kilo.py`"
# The plan of #10283 (pull request #10293): a run with drift ends `Succeeded`.
PLAN_10283 = "## What Changes\n\n- A run with drift ends `Succeeded`, with one log line.\n"


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=STAGE_REPO)


@pytest.fixture
def gate_repo(
    stage_repo: StageRepo, openspec_fake: OpenSpecFake, github_api: GitHubApiFake
) -> StageRepo:
    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    openspec_fake.script(validate_args(PHASE_CHANGE), 0, VALID_REPORT)
    github_api.route(
        "POST",
        PULLS,
        github_json({"number": 5, "html_url": "https://example.com/pull/5"}, status=201),
    )
    github_api.route(
        "POST", f"{PULLS}/5/requested_reviewers", github_json({"requested_reviewers": []})
    )
    return stage_repo


def _route_item(
    api: GitHubApiFake,
    number: int,
    *,
    state: str = "closed",
    reason: str | None = "completed",
    pull: dict[str, Any] | None = None,
    status: int = 200,
) -> None:
    """Answer the read of the issue or pull request `number`."""
    payload: dict[str, Any] = {
        "number": number,
        "title": f"item {number}",
        "state": state,
        "state_reason": reason,
        "created_at": "2026-01-01T00:00:00Z",
    }
    if pull is not None:
        payload["pull_request"] = pull
    api.route("GET", f"{ISSUES}/{number}", github_json(payload, status=status))


def _reads(api: GitHubApiFake, number: int) -> int:
    path = f"/repos/{STAGE_REPO}/issues/{number}"
    return sum(1 for r in api.sent if r.method == "GET" and r.url.path == path)


def _with(extra: dict[str, str]) -> Callable[[datetime], dict[str, str]]:
    """The neutral plan, with each text of `extra` at the end of the file of its name."""

    def files(now: datetime) -> dict[str, str]:
        plan = plan_files(now.date())
        for name, text in extra.items():
            path = f"{PHASE_ROOT}/{name}"
            plan[path] = f"{plan.get(path, '')}\n{text}"
        return plan

    return files


def _publish(
    store: InMemoryRoadmapStore,
    repo: StageRepo,
    tmp_path: Path,
    extra: dict[str, str],
    *,
    body: str = BODY,
) -> tuple[StageJobRun, int]:
    now = datetime.now(UTC)
    folders, number = prepare_run(store, repo, tmp_path, now=now, body=body)
    hand_over(folders, _with(extra)(now))
    return publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=now), number


def _record(store: InMemoryRoadmapStore, number: int) -> dict[str, str]:
    item = store.item(number)
    assert item is not None
    return {str(key): value for key, value in item.job_record.items() if value is not None}


def _branches(repo: StageRepo) -> list[str]:
    return repo.origin_git("branch", "--format=%(refname:short)").split()


def _opened_pulls(api: GitHubApiFake) -> int:
    return sum(1 for r in api.sent if r.method == "POST" and r.url.path == PULLS)


def _refusal(store: InMemoryRoadmapStore, run: StageJobRun, repo: StageRepo, number: int) -> str:
    """The reason of a plan that `publish` refused as `plan_defect`, with no branch."""
    record = _record(store, number)
    assert (run.exit_code, record.get(StageRecordKey.FAILED_CLASS), _branches(repo)) == (
        StageJobExit.FAILURE,
        FailureClass.PLAN_DEFECT.value,
        ["main"],
    )
    return record[StageRecordKey.FAILED_DETAIL]


@pytest.mark.parametrize(
    "proposal",
    [
        FEASIBILITY_10056,
        "## Feasibility\n\n**Premise false:** #10066 replaced the alert of the issue.\n",
        "## Feasibility\n\n- The premise of the issue is false: no code defines the ticket.\n",
    ],
    ids=["replaced-alert", "marker", "sentence"],
)
def test_a_plan_that_finds_the_premise_false_returns_the_item_and_opens_no_pull_request(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    proposal: str,
) -> None:
    run, number = _publish(store, gate_repo, tmp_path, {"proposal.md": proposal})

    item = store.item(number)
    assert item is not None
    comments = "\n".join(comment.body for comment in store.comments_on(number))
    evidence = proposal.strip().splitlines()[-1].lstrip("- ")[:40]
    assert (run.exit_code, item.status, _opened_pulls(github_api), _branches(gate_repo)) == (
        StageJobExit.RESULT,
        "New",
        0,
        ["main"],
    )
    assert evidence in comments
    assert _record(store, number)[RefineRecordKey.NEXT_STEP] == "edit"


def test_a_plan_that_confirms_its_premise_is_pushed(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path
) -> None:
    proposal = (
        "## Feasibility\n\nThe premise is confirmed: `keep` drops the last comment. No "
        "replacement of the function exists.\n"
    )

    run, _ = _publish(store, gate_repo, tmp_path, {"proposal.md": proposal})

    assert (run.exit_code, _branches(gate_repo)) == (StageJobExit.RESULT, [BRANCH, "main"])


@pytest.mark.parametrize(
    ("design", "cited", "answer"),
    [
        (DESIGN_10230, 10053, {"reason": "not_planned"}),
        ("The change builds on plan pull request #10224.\n", 10224, {"pull": {"merged_at": None}}),
        (DESIGN_10254, 10043, {"reason": "completed"}),
    ],
    ids=["not-planned", "unmerged-pull", "closed-tracker"],
)
def test_a_plan_that_builds_on_closed_work_is_a_plan_defect_that_names_it(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    design: str,
    cited: int,
    answer: dict[str, Any],
) -> None:
    _route_item(github_api, cited, **answer)

    run, number = _publish(store, gate_repo, tmp_path, {"design.md": design})

    assert f"#{cited}" in _refusal(store, run, gate_repo, number)


def test_a_plan_that_names_the_state_of_closed_work_is_pushed_after_one_read_of_each_item(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    design = (
        "#10053 closed as not planned, so this change builds the watch. #10053 named it first.\n"
        "#10043 is closed. #10273 tracks the cause. #9034 added the spend record.\n"
        "The change builds on the merged pull request #10266.\n"
    )
    _route_item(github_api, 10053, reason="not_planned")
    _route_item(github_api, 10043)
    _route_item(github_api, 10273, state="open", reason=None)
    _route_item(github_api, 9034)
    _route_item(github_api, 10266, pull={"merged_at": "2026-12-01T00:00:00Z"})

    run, _ = _publish(
        store, gate_repo, tmp_path, {"design.md": design, "proposal.md": "See #10053.\n"}
    )

    assert (run.exit_code, _branches(gate_repo)) == (StageJobExit.RESULT, [BRANCH, "main"])
    assert [_reads(github_api, n) for n in (10053, 10043, 10273, 9034, 10266)] == [1] * 5


def test_a_failed_read_of_a_cited_item_is_ci_infra(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    _route_item(github_api, 10053, status=403)

    run, number = _publish(store, gate_repo, tmp_path, {"design.md": DESIGN_10230})

    record = _record(store, number)
    assert (run.exit_code, record.get(StageRecordKey.FAILED_CLASS), _branches(gate_repo)) == (
        StageJobExit.EVICTED,
        FailureClass.CI_INFRA.value,
        ["main"],
    )


@pytest.mark.parametrize(
    "source",
    ["", f"Sample source: {KILO_EVENT_TEST}\n", "Sample source: the shape of the event.\n"],
    ids=["none", "a-test-of-the-repository", "no-capture-and-no-link"],
)
def test_a_plan_that_parses_outside_output_with_no_sample_of_its_own_is_a_plan_defect(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path, source: str
) -> None:
    run, number = _publish(store, gate_repo, tmp_path, {"design.md": f"{DESIGN_10289}{source}"})

    assert "Sample source" in _refusal(store, run, gate_repo, number)


@pytest.mark.parametrize(
    "design",
    [
        f"{DESIGN_10289}Sample source: `kilo run --format json` against a local fake server.\n",
        f"{DESIGN_10289}**Sample source:** https://example.com/kilo/events.schema.json\n",
        "The adapter parses the report of `uv run devops scan all --format json`.\n",
        "- Verification: `$ ruff check --output-format json` passes and the parser test passes.\n",
    ],
    ids=["capture-command", "schema-link", "own-tool", "verification-only"],
)
def test_a_plan_with_a_sample_or_no_outside_output_is_pushed(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path, design: str
) -> None:
    run, _ = _publish(store, gate_repo, tmp_path, {"design.md": design})

    assert run.exit_code is StageJobExit.RESULT, run


@pytest.mark.parametrize(
    "plan",
    [PLAN_10283, f"{PLAN_10283}\nCause: unknown\n"],
    ids=["no-cause", "unknown-cause"],
)
def test_a_plan_of_an_alert_issue_that_names_no_cause_is_a_plan_defect(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    plan: str,
) -> None:
    _route_item(github_api, 1, state="open", reason=None)

    run, number = _publish(store, gate_repo, tmp_path, {"proposal.md": plan}, body=ALERT_BODY)

    assert "Cause:" in _refusal(store, run, gate_repo, number)


def test_a_plan_of_an_alert_issue_that_names_its_cause_is_pushed(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    plan = f"{PLAN_10283}\n**Cause:** the repository setting `enabled` drifted from the stack.\n"

    run, _ = _publish(store, gate_repo, tmp_path, {"proposal.md": plan}, body=ALERT_BODY)

    assert run.exit_code is StageJobExit.RESULT, run


def _inputs(folders: RunFolders) -> StageAgentInput:
    text = (folders.work / CONST_ROADMAP_PHASE_INPUT_FILE).read_text(encoding="utf-8")
    return StageAgentInput.model_validate_json(text)


def test_the_task_of_an_alert_issue_holds_the_merged_changes_that_name_the_alert(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    gate_repo.git(
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "fix(monitoring): exit 0 on drift (#10240)\n\nGitHubSettingsDriftFailed fired on drift.",
    )
    gate_repo.git("commit", "-q", "--allow-empty", "-m", "fix(ci): an unrelated change (#10241)")
    gate_repo.git("push", "-q", "origin", "main")
    _route_item(github_api, 1, state="open", reason=None)

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    task = stage_task(_inputs(folders), Path("/run/roadmap/work/github"), ())
    assert "GitHubSettingsDriftFailed` since 2026-01-01" in task
    assert "fix(monitoring): exit 0 on drift (#10240)" in task
    assert "(#10241)" not in task
    assert "no live alert" in task


def test_the_task_of_another_issue_holds_no_alert(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC))

    task = stage_task(_inputs(folders), Path("/run/roadmap/work/github"), ())
    assert ("live alert" in task, _reads(github_api, 1)) == (False, 0)


def test_a_failed_read_of_the_filing_time_of_an_alert_issue_fails_the_item_as_ci_infra(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    _route_item(github_api, 1, status=403)
    folders = RunFolders(tmp_path / "run").make()
    number = seed_stageable(store, body=ALERT_BODY)

    prepare_stage_job(store, folders, repo=STAGE_REPO, item=number, source=gate_repo.clone)

    assert _record(store, number)[StageRecordKey.FAILED_CLASS] == FailureClass.CI_INFRA.value
    assert json.loads((folders.state / "state.json").read_text(encoding="utf-8"))["ended"]
