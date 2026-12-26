"""The checks of the text of a plan of the stage Job (#10317, #10318, #10319, #10321).

`publish` returns an item whose plan finds the premise false, with no pull request. It refuses a
plan that builds on closed or unmerged work, a plan that parses the output of an outside tool with
no sample of its own, and a plan of an alert issue that names no cause. `prepare` reads the firing
state of the alert from Alertmanager and the merged changes that name it: the stage input holds
both, and a quiet alert with a merged fix closes the issue. The fixtures are the lines of the
closed plan pull requests #10228, #10288, #10290, #10293 and #10298, the plan lines that a review
found refused in error, and the alert issues #10283, #10274 and #10056.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx2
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
from devops_cli.roadmap.stores.store import (
    CloseReason,
    GitHubState,
    ItemField,
    RefineRecordKey,
    StageRecordKey,
)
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

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

BRANCH = "fix/1-the-job-drops-a-comment"
PULLS = f"/repos/{STAGE_REPO}/pulls"
ISSUES = f"/repos/{STAGE_REPO}/issues"
BODY = "The job drops the last comment of a thread."
ALERT_NAME = "GitHubSettingsDriftFailed"
ALERT_BODY = (
    "### Incident Trigger (warning_alert)\n\n"
    "Warning alert `GitHubSettingsDriftFailed` active for 23 min (>= 15 min).\n\n"
    "Labels: {'alertname': 'GitHubSettingsDriftFailed', 'severity': 'warning'}\n\n"
    "<!-- devops-incident-class -->\n"
    "<!-- devops-incident-class: warning:GitHubSettingsDriftFailed:ns=argo-workflows -->"
)
# The incident issue #10274, whose alert `KubePodPhaseFailed` the plan of #10291 would silence.
ALERT_BODY_10274 = (
    "### Incident Trigger (critical_alert)\n\n"
    "Critical alert `KubePodPhaseFailed` active for 22 min.\n\n"
    "Labels: {'alertname': 'KubePodPhaseFailed', 'severity': 'critical', 'namespace': 'devops'}\n\n"
    "<!-- devops-incident-class -->\n"
    "<!-- devops-incident-class: critical:KubePodPhaseFailed:ns=devops -->"
)
# The incident issue #10056, whose alert `RoadmapServiceRoundsTicket3d` #10066 had replaced.
ALERT_BODY_10056 = (
    "### Incident Trigger (warning_alert)\n\n"
    "Warning alert `RoadmapServiceRoundsTicket3d` active for 18 min (>= 15 min).\n\n"
    "Labels: {'alertname': 'RoadmapServiceRoundsTicket3d', 'severity': 'warning'}\n\n"
    "<!-- devops-incident-class -->\n"
    "<!-- devops-incident-class: warning:RoadmapServiceRoundsTicket3d:ns=devops -->"
)
_AM_URL = "http://alertmanager.example.com:9093"
DRIFT_FIX = "fix(monitoring): exit 0 on drift (#10240)"
# The Feasibility section of the plan of #10056 (pull request #10228).
FEASIBILITY_10056 = (
    "## Feasibility\n\n"
    "Confirmed in this checkout with the probes below.\n\n"
    "- **The alert of the issue no longer exists in this tree.** "
    "`git grep -n RoadmapServiceRoundsTicket3d -- k8s/` finds no line. #10066 replaced the four "
    "hand-rendered alerts with `sloth generate` output.\n"
)
VERDICT_10056 = (
    "**Premise verdict:** false. The alert of the issue no longer exists: #10066 replaced it."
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


def _alertmanager(
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    *,
    firing: bool,
    suppressed: str | None = None,
) -> None:
    """Set `roadmap.incident.alertmanager_url` and serve an Alertmanager whose alert of
    `ALERT_NAME` fires, or that holds no alert. With `suppressed` (`silenced` or `inhibited`), the
    alert is in that state, so a query that sets that filter to false does not list it. The
    always-firing `Watchdog` alert is in each answer."""
    config(roadmap={"incident": {"alertmanager_url": _AM_URL}})

    def serve(request: httpx2.Request) -> httpx2.Response | None:
        if not str(request.url).startswith(f"{_AM_URL}/api/v2/"):
            return None
        if request.url.path != "/api/v2/alerts":
            return httpx2.Response(200, json=[])
        hidden = suppressed is not None and request.url.params.get(suppressed) == "false"
        names = ["Watchdog", ALERT_NAME] if firing and not hidden else ["Watchdog"]
        alerts = [{"labels": {"alertname": name}} for name in names]
        return httpx2.Response(200, json=alerts)

    github_api.serve(serve)


def _answer_alertmanager(
    config: Callable[..., Path], github_api: GitHubApiFake, reply: str
) -> None:
    """Set `roadmap.incident.alertmanager_url` and answer each request with status 200 and
    `reply`."""
    config(roadmap={"incident": {"alertmanager_url": _AM_URL}})

    def serve(request: httpx2.Request) -> httpx2.Response | None:
        if not str(request.url).startswith(_AM_URL):
            return None
        return httpx2.Response(200, text=reply)

    github_api.serve(serve)


def _refuse_alertmanager(config: Callable[..., Path], github_api: GitHubApiFake) -> None:
    """Set `roadmap.incident.alertmanager_url` and refuse each connection to it."""
    config(roadmap={"incident": {"alertmanager_url": _AM_URL}})

    def refuse(request: httpx2.Request) -> httpx2.Response | None:
        if not str(request.url).startswith(_AM_URL):
            return None
        raise httpx2.ConnectError("Connection refused", request=request)

    github_api.serve(refuse)


def _drift_fix(repo: StageRepo, subject: str = DRIFT_FIX, *, names: str = ALERT_NAME) -> None:
    """Commit on the default branch of `repo` a merged change whose message holds `names`."""
    repo.git("commit", "-q", "--allow-empty", "-m", f"{subject}\n\n{names} fired.")
    repo.git("commit", "-q", "--allow-empty", "-m", "fix(ci): an unrelated change (#10241)")
    repo.git("push", "-q", "origin", "main")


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
    proposal: str | None = None,
) -> tuple[StageJobRun, int]:
    """Publish the neutral plan with `extra` at the end of its files, or with `proposal` in place
    of its proposal."""
    now = datetime.now(UTC)
    folders, number = prepare_run(store, repo, tmp_path, now=now, body=body)
    files = _with(extra)(now)
    if proposal is not None:
        files[f"{PHASE_ROOT}/proposal.md"] = proposal
    hand_over(folders, files)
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
        f"{FEASIBILITY_10056}\n{VERDICT_10056}\n",
        "## Feasibility\n\n- Premise verdict: false - no code defines the ticket.\n",
        "## Feasibility\n\n```sh\n# a probe\ngit grep ticket\n```\n\n**Premise verdict: false**\n",
        "## Feasibility\n\n**Premise verdict:** false because #10066 replaced the alert.\n",
        "## Feasibility\n\nPremise verdict: false since the merge of the fix.\n",
        "## Feasibility\n\nPremise verdict: false! The function is gone.\n",
        "## Feasibility\n\nPremise verdict: false/gone\n",
    ],
    ids=["plan-10228", "list-item", "after-a-code-block", "because", "since", "mark", "slash"],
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
    assert (run.exit_code, item.status, _opened_pulls(github_api), _branches(gate_repo)) == (
        StageJobExit.RESULT,
        "New",
        0,
        ["main"],
    )
    assert "The plan of this item finds its premise false" in comments
    assert "Premise verdict" in comments
    assert _record(store, number)[RefineRecordKey.NEXT_STEP] == "edit"


@pytest.mark.parametrize(
    "proposal",
    [
        "## Feasibility\n\n**Premise verdict:** holds. So no premise of the issue is false.\n",
        '## Feasibility\n\nThe agent said "the premise is false" in its first message.\n',
        "## Feasibility\n\n- Rejected: the premise is wrong and the job needs no change.\n",
        "## Feasibility\n\nThe README.md premise is false, so the plan edits no README line.\n",
        "## Feasibility\n\n- The alert is replaced by a recording rule in this change.\n",
        f"{FEASIBILITY_10056}",
        "## Feasibility\n\n```\nPremise verdict: false\n```\n\nPremise verdict: holds\n",
        "## Feasibility\n\n> Premise verdict: false\n\nPremise verdict: holds\n",
        "## What Changes\n\nPremise verdict: false\n",
    ],
    ids=[
        "no-premise-is-false",
        "quoted-message",
        "rejected-alternative",
        "side-detail",
        "replaced-by-this-change",
        "prose-with-no-verdict",
        "code-block",
        "quote",
        "other-section",
    ],
)
def test_a_plan_whose_prose_speaks_of_a_premise_is_pushed(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path, proposal: str
) -> None:
    run, _ = _publish(store, gate_repo, tmp_path, {"proposal.md": proposal})

    assert (run.exit_code, _branches(gate_repo)) == (StageJobExit.RESULT, [BRANCH, "main"])


@pytest.mark.parametrize(
    "feasibility",
    [
        "",
        FEASIBILITY_10056,
        "## Feasibility\n\n```\nPremise verdict: holds\n```\n",
        "## Feasibility\n\n> Premise verdict: holds\n",
        "## What Changes\n\nPremise verdict: false\n",
        "## Feasibility\n\n**Premise verdict:** unclear\n",
        "## Feasibility\n\n**Premise verdict:**\n",
        "## Feasibility\n\nPremise verdict: holds\n\nPremise verdict: partly\n",
    ],
    ids=[
        "no-section",
        "prose-only",
        "code-block",
        "quote",
        "other-section",
        "another-value",
        "no-value",
        "one-good-one-bad",
    ],
)
def test_a_proposal_with_no_clear_verdict_is_a_plan_defect_and_keeps_the_item(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path, feasibility: str
) -> None:
    proposal = f"## Why\n\nThe job drops the last comment of a thread.\n\n{feasibility}"

    run, number = _publish(store, gate_repo, tmp_path, {}, proposal=proposal)

    item = store.item(number)
    assert item is not None
    assert "Premise verdict" in _refusal(store, run, gate_repo, number)
    assert item.status == "Ready"


def test_a_plan_of_only_a_proposal_with_a_false_verdict_returns_the_item(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path
) -> None:
    now = datetime.now(UTC)
    folders, number = prepare_run(store, gate_repo, tmp_path, now=now, body=BODY)
    hand_over(
        folders,
        {
            f"{PHASE_ROOT}/.openspec.yaml": (
                f"schema: spec-driven\ncreated: {now.date().isoformat()}\nskip_specs: true\n"
            ),
            f"{PHASE_ROOT}/proposal.md": f"## Feasibility\n\n{VERDICT_10056}\n",
        },
    )

    run = publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=now)

    item = store.item(number)
    assert item is not None
    assert (run.exit_code, item.status) == (StageJobExit.RESULT, "New")


@pytest.mark.parametrize(
    ("design", "cited", "answer"),
    [
        (DESIGN_10230, 10053, {"reason": "not_planned"}),
        ("The change builds on plan pull request #10224.\n", 10224, {"pull": {"merged_at": None}}),
        (DESIGN_10254, 10043, {"reason": "completed"}),
        ("## Dependencies\n\n- #10053: the watch.\n", 10053, {"reason": "not_planned"}),
        ("**Blocked by:** #10053\n", 10053, {"reason": "duplicate"}),
        ("This change depends on #9001 and #10053.\n", 10053, {"reason": "not_planned"}),
        (
            f"It builds on [#10224](https://github.com/{STAGE_REPO}/pull/10224).\n",
            10224,
            {"pull": {"merged_at": None}},
        ),
        ("The tracker #10053 holds the decision.\n", 10053, {"reason": "not_planned"}),
        ("The cause tracker is #10043.\n", 10043, {"reason": "completed"}),
        ("#10043 is the open tracker of the cause.\n", 10043, {"reason": "completed"}),
        ("The open tracker #10043 holds the cause.\n", 10043, {"reason": "completed"}),
    ],
    ids=[
        "not-planned",
        "unmerged-pull",
        "closed-tracker",
        "dependencies-section",
        "blocked-by",
        "second-of-a-list",
        "own-link",
        "tracker-closed-as-not-planned",
        "cause-tracker-is",
        "is-the-open-tracker",
        "the-open-tracker",
    ],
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
    _route_item(github_api, 9001, state="open", reason=None)
    _route_item(github_api, cited, **answer)

    run, number = _publish(store, gate_repo, tmp_path, {"design.md": design})

    assert f"#{cited}" in _refusal(store, run, gate_repo, number)


@pytest.mark.parametrize(
    "design",
    [
        "#10053 and #10043 are both closed as not planned.\n",
        "Closed as not planned: #10053, #10043.\n",
        "#10053 named this first, and #10043 (v0.3.1) added the record.\n",
        "PR #10224 was not merged. #10053 records the decision.\n",
        '`Depends on #10053` is the form of a line. The issue said "tracked in #10053".\n',
        "This change does not depend on #10053 and does not wait for #10043.\n",
        "```\nDepends on #10053\n```\n",
        "> Blocked by #10053\n",
        "It depends on dan-petty/homelab#294 and #10053.\n",
        "Tracked in [#294](https://github.com/dan-petty/homelab/issues/294).\n",
        "#10053 is the parent of this work.\n",
        "## Dependencies\n\nNone. Step 5 removes the series that #10053 reads.\n",
        "The log said `failed. Depends on #10053` at the start.\n",
        'The issue said "It failed! Blocked by #10053" in a comment.\n',
        "## Dependencies\n\nThe run printed `ok; #10053` once.\n",
        "## Dependencies\n\nNone, but #10053 reads the series.\n",
        "## Dependencies\n\nNone - #10053 is background.\n",
        "## Dependencies\n\nNo dependency. #10053 reads the series.\n",
        "Nothing in this change depends on #10053.\n",
        "## Dependencies\n\nNothing in this change depends on #10053.\n",
        "This was previously blocked by #10053.\n",
        "## Dependencies\n\nIt was previously blocked by #10053.\n",
    ],
    ids=[
        "both-closed",
        "closed-list",
        "history",
        "history-of-a-pull",
        "quoted",
        "negated",
        "code-block",
        "quote",
        "other-repository",
        "link-of-another-repository",
        "parent",
        "section-that-says-none",
        "code-span-with-a-period",
        "quote-with-a-mark",
        "code-span-in-the-section",
        "none-comma",
        "none-dash",
        "no-dependency",
        "nothing-depends",
        "nothing-depends-in-the-section",
        "previously",
        "previously-in-the-section",
    ],
)
def test_a_plan_that_cites_history_is_pushed_with_no_read(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    design: str,
) -> None:
    for number in (10053, 10043, 10224):
        _route_item(github_api, number, reason="not_planned")

    run, _ = _publish(store, gate_repo, tmp_path, {"design.md": design})

    assert run.exit_code is StageJobExit.RESULT, run
    assert [_reads(github_api, n) for n in (294, 10053, 10043, 10224)] == [0] * 4


@pytest.mark.parametrize(
    "statement",
    [
        "#10053 is closed as not planned.",
        "#9001 and #10053 are both closed as not planned.",
        "Closed as not planned: #9001, #10053.",
        f"[#10053](https://github.com/{STAGE_REPO}/issues/10053) is closed.",
        "#10053 (v0.3.1) is closed.",
        "#10053 was not merged.",
    ],
)
def test_a_dependency_that_the_plan_says_is_closed_is_pushed_after_one_read(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    statement: str,
) -> None:
    _route_item(github_api, 10053, reason="not_planned")
    design = f"## Dependencies\n\n- {statement}\n"
    _route_item(github_api, 9001, state="open", reason=None)

    run, _ = _publish(
        store, gate_repo, tmp_path, {"design.md": design, "tasks.md": "Depends on #10053.\n"}
    )

    assert run.exit_code is StageJobExit.RESULT, run
    assert _reads(github_api, 10053) == 1


def test_a_completed_dependency_and_an_open_tracker_are_pushed(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    _route_item(github_api, 10273, state="open", reason=None)
    _route_item(github_api, 10266, pull={"merged_at": "2026-12-01T00:00:00Z"})
    _route_item(github_api, 9034)
    _route_item(github_api, 772)
    design = (
        "#10273 tracks the cause. It builds on #10266 and depends on #9034. The tracker #772 "
        "named the decision.\n"
    )

    run, _ = _publish(store, gate_repo, tmp_path, {"design.md": design})

    assert run.exit_code is StageJobExit.RESULT, run
    assert [_reads(github_api, n) for n in (10273, 10266, 9034, 772)] == [1] * 4


def test_the_next_run_holds_the_findings_of_the_refused_plan(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    _route_item(github_api, 10053, reason="not_planned")
    _, number = _publish(store, gate_repo, tmp_path, {"design.md": DESIGN_10230})
    folders = RunFolders(tmp_path / "next").make()

    later = datetime.now(UTC) + timedelta(days=2)

    prepare_stage_job(
        store, folders, repo=STAGE_REPO, item=number, source=gate_repo.clone, now=later
    )

    task = stage_task(_inputs(folders), Path("/run/roadmap/work/github"), ())
    assert "The plan cites #10053" in task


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
    [
        "",
        f"Sample source: {KILO_EVENT_TEST}\n",
        "Sample source: the shape of the event.\n",
        "Sample source: `the shape of the event`.\n",
        "Sample source: `git log --oneline`.\n",
        "Sample source: `kilo run < tests/fixtures/kilo.jsonl`.\n",
        f"Sample source: https://github.com/{STAGE_REPO}/blob/main/tests/test_kilo.py\n",
        "Sample source: https://github.com/Kilo-Org/kilocode/issues/5\n",
    ],
    ids=[
        "none",
        "a-test-of-the-repository",
        "no-capture-and-no-link",
        "text-in-backticks",
        "command-of-another-program",
        "command-that-reads-a-test",
        "link-into-the-repository",
        "link-of-an-issue",
    ],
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
        "The test fixtures of `kubectl get pods -o json` move to the fixture folder.\n",
        f"{DESIGN_10289}Sample source: `docker run example/kilo kilo run --format json`.\n",
        "## Rejected alternatives\n\n- Parse `ruff check --output-format json` for the figure.\n",
        "## Existing Tool Considered\n\n`kubectl version -o json` gives a version to parse. No.\n",
        f"{DESIGN_10289}Sample source: `kilo run --format json > tests/fixtures/kilo.jsonl`.\n",
        f"{DESIGN_10289}Sample source: `kilo run --format json | tee tests/fixtures/kilo.jsonl`.\n",
    ],
    ids=[
        "capture-command",
        "schema-link",
        "own-tool",
        "verification-only",
        "fixtures-and-no-parse",
        "capture-in-a-container",
        "rejected-alternative",
        "tool-that-was-not-chosen",
        "redirect-into-the-tests",
        "tee-into-the-tests",
    ],
)
def test_a_plan_with_a_sample_or_no_outside_output_is_pushed(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path, design: str
) -> None:
    run, _ = _publish(store, gate_repo, tmp_path, {"design.md": design})

    assert run.exit_code is StageJobExit.RESULT, run


@pytest.mark.parametrize(
    "plan",
    [
        PLAN_10283,
        f"{PLAN_10283}\nCause: unknown\n",
        f"{PLAN_10283}\n**Cause:** unknown\n",
        f"{PLAN_10283}\n**Cause:** n/a\n",
        f"{PLAN_10283}\n- **Cause:** none\n",
        f"{PLAN_10283}\n**Cause**: `unknown`.\n",
        f"{PLAN_10283}\nCause: not yet known, see the log.\n",
    ],
    ids=["no-cause", "unknown", "bold-unknown", "bold-n-a", "list-none", "code", "not-known"],
)
@pytest.mark.parametrize(
    "body",
    [ALERT_BODY, ALERT_BODY_10274, ALERT_BODY_10056],
    ids=["10283", "10274", "10056"],
)
def test_a_plan_of_an_alert_issue_that_names_no_cause_is_a_plan_defect(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
    plan: str,
    body: str,
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(config, github_api, firing=True)

    run, number = _publish(store, gate_repo, tmp_path, {"proposal.md": plan}, body=body)

    assert "Cause:" in _refusal(store, run, gate_repo, number)


def test_a_plan_of_an_alert_issue_that_names_its_cause_is_pushed(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(config, github_api, firing=True)
    plan = f"{PLAN_10283}\n**Cause:** the repository setting `enabled` drifted from the stack.\n"

    run, _ = _publish(store, gate_repo, tmp_path, {"proposal.md": plan}, body=ALERT_BODY)

    assert run.exit_code is StageJobExit.RESULT, run


def test_a_cause_that_starts_with_the_word_unknown_is_a_cause(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(config, github_api, firing=True)
    plan = f"{PLAN_10283}\n**Cause:** unknown field `drift` fails the parse of the manifest.\n"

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
    config: Callable[..., Path],
) -> None:
    _drift_fix(gate_repo)
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(config, github_api, firing=True)

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    task = stage_task(_inputs(folders), Path("/run/roadmap/work/github"), ())
    assert "GitHubSettingsDriftFailed` since 2026-01-01" in task
    assert DRIFT_FIX in task
    assert "(#10241)" not in task
    assert "reported the alert as firing" in task


def test_the_stage_input_of_a_firing_alert_holds_true_and_the_merged_changes(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _drift_fix(gate_repo)
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(config, github_api, firing=True)

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    alert = _inputs(folders).alert
    assert alert is not None
    assert (alert.name, alert.firing) == (ALERT_NAME, True)
    assert len(alert.changes) == 1
    assert alert.changes[0].endswith(DRIFT_FIX)


def test_the_stage_input_of_a_quiet_alert_with_no_merged_fix_holds_false_and_starts_the_agent(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(config, github_api, firing=False)

    folders, number = prepare_run(
        store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY
    )

    alert = _inputs(folders).alert
    assert alert is not None
    assert (alert.name, alert.firing, alert.changes) == (ALERT_NAME, False, ())
    item = store.item(number)
    assert item is not None
    assert item.state is GitHubState.OPEN


@pytest.mark.parametrize("suppressed", ["silenced", "inhibited"])
def test_a_suppressed_alert_fires_and_closes_no_issue(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
    suppressed: str,
) -> None:
    _drift_fix(gate_repo)
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(config, github_api, firing=True, suppressed=suppressed)

    folders, number = prepare_run(
        store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY
    )

    alert = _inputs(folders).alert
    assert alert is not None
    assert alert.firing is True
    item = store.item(number)
    assert item is not None
    assert item.state is GitHubState.OPEN


@pytest.mark.parametrize(
    ("subject", "names"),
    [
        ("docs(spec): plan #10283 warning alert drift", ALERT_NAME),
        (DRIFT_FIX, f"{ALERT_NAME}V2"),
    ],
    ids=["not-a-fix", "another-alert"],
)
def test_a_quiet_alert_with_no_merged_fix_of_its_own_stays_open(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
    subject: str,
    names: str,
) -> None:
    _drift_fix(gate_repo, subject, names=names)
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(config, github_api, firing=False)

    folders, number = prepare_run(
        store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY
    )

    task = stage_task(_inputs(folders), Path("/run/roadmap/work/github"), ())
    assert "reported the alert as not firing" in task
    item = store.item(number)
    assert item is not None
    assert item.state is GitHubState.OPEN


@pytest.mark.parametrize("case", ["reopened", "quoted-body"])
def test_a_quiet_alert_closes_no_issue_that_a_person_reopened_or_that_quotes_an_incident(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
    case: str,
) -> None:
    _drift_fix(gate_repo)
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(config, github_api, firing=False)
    body = (
        ALERT_BODY if case == "reopened" else f"The incident job writes this body:\n\n{ALERT_BODY}"
    )
    number = seed_stageable(store, body=body)
    if case == "reopened":
        store.close_by_hand(number, CloseReason.COMPLETED)
        store.reopen_issue(number)
        reopened = store.item(number)
        assert reopened is not None
        store.set_field(reopened, ItemField.STATUS, "Ready")
    folders = RunFolders(tmp_path / "run").make()

    run = prepare_stage_job(
        store, folders, repo=STAGE_REPO, item=number, source=gate_repo.clone, now=datetime.now(UTC)
    )

    assert run is None
    item = store.item(number)
    assert item is not None
    assert item.state is GitHubState.OPEN


def test_a_quiet_alert_with_a_merged_fix_closes_the_issue_and_plans_nothing(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _drift_fix(gate_repo)
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(config, github_api, firing=False)
    folders = RunFolders(tmp_path / "run").make()
    number = seed_stageable(store, body=ALERT_BODY)

    run = prepare_stage_job(
        store, folders, repo=STAGE_REPO, item=number, source=gate_repo.clone, now=datetime.now(UTC)
    )

    item = store.item(number)
    comment = "\n".join(entry.body for entry in store.comments_on(number))
    assert run is not None
    assert run.exit_code is StageJobExit.RESULT
    assert item is not None
    assert (item.state, item.state_reason) == (
        GitHubState.CLOSED,
        CloseReason.COMPLETED.value,
    )
    assert ALERT_NAME in comment
    assert DRIFT_FIX in comment
    assert (folders.work / CONST_ROADMAP_PHASE_INPUT_FILE).exists() is False
    assert (_branches(gate_repo), _opened_pulls(github_api)) == (["main"], 0)


@pytest.mark.parametrize("reason", ["refused", "unset-url", "not-json", "no-watchdog"])
def test_an_alertmanager_read_that_fails_ends_the_item_as_ci_infra_with_no_agent(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
    caplog: pytest.LogCaptureFixture,
    reason: str,
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    if reason == "unset-url":
        config(roadmap={"incident": {"alertmanager_url": None}})
    elif reason == "refused":
        _refuse_alertmanager(config, github_api)
    else:
        reply = "<html>sign in</html>" if reason == "not-json" else "[]"
        _answer_alertmanager(config, github_api, reply)
    folders = RunFolders(tmp_path / "run").make()
    number = seed_stageable(store, body=ALERT_BODY)

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        run = prepare_stage_job(
            store,
            folders,
            repo=STAGE_REPO,
            item=number,
            source=gate_repo.clone,
            now=datetime.now(UTC),
        )

    assert run is not None
    assert run.exit_code is StageJobExit.EVICTED
    assert f"class={FailureClass.CI_INFRA.value} " in caplog.text
    assert json.loads((folders.state / "state.json").read_text(encoding="utf-8"))["ended"] is True
    assert (folders.work / CONST_ROADMAP_PHASE_INPUT_FILE).exists() is False
    assert (_branches(gate_repo), _opened_pulls(github_api)) == (["main"], 0)


def test_the_task_of_another_issue_holds_no_alert(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC))

    task = stage_task(_inputs(folders), Path("/run/roadmap/work/github"), ())
    assert ("live alert" in task, _reads(github_api, 1)) == (False, 0)


def test_a_failed_read_of_the_filing_time_of_an_alert_issue_fails_the_item_as_ci_infra(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, status=403)
    _alertmanager(config, github_api, firing=True)
    folders = RunFolders(tmp_path / "run").make()
    number = seed_stageable(store, body=ALERT_BODY)

    prepare_stage_job(store, folders, repo=STAGE_REPO, item=number, source=gate_repo.clone)

    assert _record(store, number)[StageRecordKey.FAILED_CLASS] == FailureClass.CI_INFRA.value
    assert json.loads((folders.state / "state.json").read_text(encoding="utf-8"))["ended"]
