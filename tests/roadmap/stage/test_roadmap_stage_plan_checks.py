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
import re
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx2
import pytest

from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.constants import (
    CONST_ROADMAP_PHASE_INPUT_FILE,
    CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS,
    CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES,
    CONST_ROADMAP_STAGE_PROMETHEUS_TIMEOUT_SECONDS,
)
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.stage import stage_plan_checks
from devops_cli.roadmap.stage.stage_job import StageJobExit, StageJobRun
from devops_cli.roadmap.stage.stage_job_phases import (
    StageAgentInput,
    prepare_stage_job,
    publish_stage_job,
    stage_task,
)
from devops_cli.roadmap.stage.stage_plan_checks import alert_prometheus
from devops_cli.roadmap.stores.store import (
    CloseReason,
    GitHubState,
    ItemField,
    RefineRecordKey,
    StageRecordKey,
)
from tests.support.fakes.github import github_json
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT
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
_PROM_URL = "http://prometheus.example.com:9090"
_PROM_RULES = "/api/v1/rules"
_PROM_QUERY = "/api/v1/query"
_PROM_RANGE = "/api/v1/query_range"
_FIRING_LABELS: dict[str, str] = {
    "__name__": "up",
    "alertname": ALERT_NAME,
    "instance": "api-1",
}
_FIRING_LABELS_TEXT = f'alertname="{ALERT_NAME}", instance="api-1"'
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


def _rule(
    name: str = ALERT_NAME, expression: str = "up == 0", *, kind: str = "alerting"
) -> dict[str, Any]:
    """One rule of a Prometheus rules reply."""
    return {"name": name, "type": kind, "query": expression}


def _rules_reply(*rules: dict[str, Any]) -> dict[str, Any]:
    """A Prometheus rules reply of the one group that holds `rules`."""
    return {"status": "success", "data": {"groups": [{"name": "g", "rules": list(rules)}]}}


def _instant_reply(*series: tuple[dict[str, str], str]) -> dict[str, Any]:
    """A Prometheus instant reply of each `(labels, value)` of `series`."""
    return {
        "status": "success",
        "data": {
            "result": [{"metric": labels, "value": [1735689600, value]} for labels, value in series]
        },
    }


def _range_reply(*series: tuple[dict[str, str], list[str]]) -> dict[str, Any]:
    """A Prometheus range reply of each `(labels, values)` of `series`."""
    return {
        "status": "success",
        "data": {
            "result": [
                {
                    "metric": labels,
                    "values": [
                        [1735689600 + index * 300, value] for index, value in enumerate(values)
                    ],
                }
                for labels, values in series
            ]
        },
    }


_PromAnswer = dict[str, Any] | httpx2.Response
_PromReply = _PromAnswer | Callable[[httpx2.Request], _PromAnswer]


def _prometheus(
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    *,
    rules: _PromReply | None = None,
    instant: _PromReply | None = None,
    ranged: _PromReply | None = None,
) -> None:
    """Set `prometheus.url` and serve `/api/v1/rules`, `/api/v1/query` and
    `/api/v1/query_range` through `github_api`. Without an argument a read answers with the alerting
    rule `up == 0` of `ALERT_NAME`, one firing series of value `0`, and the range of that series
    with the values `0` and `3`. Each argument replaces the answer of its read: a `dict` answers as
    JSON, an `httpx2.Response` as it is, and a callable decides from the request."""
    config(prometheus={"url": _PROM_URL})
    answers: dict[str, _PromReply] = {
        _PROM_RULES: _rules_reply(_rule()) if rules is None else rules,
        _PROM_QUERY: _instant_reply((_FIRING_LABELS, "0")) if instant is None else instant,
        _PROM_RANGE: (_range_reply((_FIRING_LABELS, ["0", "3"])) if ranged is None else ranged),
    }

    def serve(request: httpx2.Request) -> httpx2.Response | None:
        if not str(request.url).startswith(_PROM_URL):
            return None
        answer = answers.get(request.url.path)
        if answer is None:
            return httpx2.Response(404)
        if callable(answer):
            answer = answer(request)
        if isinstance(answer, httpx2.Response):
            return answer
        return httpx2.Response(200, json=answer)

    github_api.serve(serve)


def _prometheus_reads(github_api: GitHubApiFake, path: str | None = None) -> list[httpx2.Request]:
    """The requests that the fake received for Prometheus, or for one `path` of it."""
    return [
        request
        for request in github_api.sent
        if str(request.url).startswith(_PROM_URL) and (path is None or request.url.path == path)
    ]


def _alertmanager(
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    *,
    firing: bool,
    suppressed: str | None = None,
    rules: _PromReply | None = None,
    instant: _PromReply | None = None,
    ranged: _PromReply | None = None,
) -> None:
    """Set `roadmap.incident.alertmanager_url` and serve an Alertmanager whose alert of
    `ALERT_NAME` fires, or that holds no alert. With `suppressed` (`silenced` or `inhibited`), the
    alert is in that state, so a query that sets that filter to false does not list it. The
    always-firing `Watchdog` alert is in each answer. The Prometheus read of `prepare` answers from
    `_prometheus`, with `rules`, `instant` and `ranged` as the answers of its reads."""
    config(roadmap={"incident": {"alertmanager_url": _AM_URL}})
    _prometheus(config, github_api, rules=rules, instant=instant, ranged=ranged)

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
        "Sample source: `kilo run --file ./tests/fixtures/kilo.jsonl`.\n",
        "Sample source: `kilo run 'tests/fixtures/kilo.jsonl'`.\n",
        "Sample source: `kilo run --note 'a -> b' --file tests/kilo.json --title 'c >d'`.\n",
        "Sample source: `kilo run --json > kilo.json tests/fixtures/kilo.jsonl`.\n",
        "Sample source: `kilo run --note 'open tests/fixtures/kilo.jsonl`.\n",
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
        "option-that-reads-a-test",
        "quoted-path-of-a-test",
        "read-between-two-quoted-redirect-signs",
        "read-after-a-redirect",
        "read-after-an-open-quote",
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
        f"{DESIGN_10289}Sample source: `kilo run 'cd /work && pytest -q tests/x.py' --format json`.\n",
        f"{DESIGN_10289}Sample source: `kilo run 'pytest tests/x.py 2>&1 | tee a.txt' --json`.\n",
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
        "test-path-inside-a-quoted-text",
        "redirect-inside-a-quoted-text",
    ],
)
def test_a_plan_with_a_sample_or_no_outside_output_is_pushed(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path, design: str
) -> None:
    run, _ = _publish(store, gate_repo, tmp_path, {"design.md": design})

    assert run.exit_code is StageJobExit.RESULT, run


def test_the_lines_that_the_prompt_asks_for_are_the_ones_that_the_checks_read() -> None:
    """The prompt gives the two verdict lines and the start of the sample line. A changed form in the
    prompt or in the checks refuses each plan that obeys the prompt."""
    prompt = load_task_prompt("roadmap_stage_coder.md")
    holds, false = re.findall(r"`(\*\*Premise verdict:\*\* [a-z]+)`", prompt)
    [sample] = re.findall(r"line that starts with `([^`]+)`", prompt)
    plans = [{"proposal.md": f"## Feasibility\n\n{line}\n"} for line in (holds, false)]
    design = f"{DESIGN_10289}{sample} `kilo run --format json`.\n"

    assert [stage_plan_checks.verdict_findings(plan) for plan in plans] == [[], []]
    assert [bool(stage_plan_checks.false_premise(plan)) for plan in plans] == [False, True]
    assert stage_plan_checks.sample_findings({"design.md": design}, repo=STAGE_REPO) == []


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


def _alert_task(folders: RunFolders) -> str:
    return stage_task(_inputs(folders), Path("/run/roadmap/work/github"), ())


def _failed_alert_prepare(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    tmp_path: Path,
) -> tuple[StageJobRun | None, RunFolders, int]:
    folders = RunFolders(tmp_path / "run").make()
    number = seed_stageable(store, body=ALERT_BODY)
    run = prepare_stage_job(
        store, folders, repo=STAGE_REPO, item=number, source=gate_repo.clone, now=datetime.now(UTC)
    )
    return run, folders, number


def test_the_task_of_a_firing_alert_holds_the_expression_the_labels_and_the_value(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(config, github_api, firing=True)

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    task = _alert_task(folders)
    alert = _inputs(folders).alert
    assert alert is not None
    assert alert.prometheus is not None
    assert [found.expression for found in alert.prometheus.rules] == ["up == 0"]
    assert alert.prometheus.truncated is False
    assert "up == 0" in task
    assert f"{_FIRING_LABELS_TEXT} value=0 max=3 min=0" in task
    assert "MUST NOT return this item for a live read of a series that this text holds" in task
    assert "truncated" not in task


def test_the_task_states_that_the_expression_returned_no_series(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(
        config,
        github_api,
        firing=True,
        instant=_instant_reply(),
        ranged=_range_reply(),
    )

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    task = _alert_task(folders)
    assert "up == 0" in task
    assert "returned no series" in task
    assert "MUST NOT return this item for a live read" not in task


def test_the_task_holds_a_series_that_only_the_range_reply_holds(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(
        config,
        github_api,
        firing=True,
        instant=_instant_reply(),
        ranged=_range_reply((_FIRING_LABELS, ["0", "3"])),
    )

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    task = _alert_task(folders)
    assert f"{_FIRING_LABELS_TEXT} value=none now max=3 min=0" in task
    assert "returned no series" not in task


def test_the_task_holds_the_series_of_the_instant_reply_first(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    gone = {"__name__": "up", "alertname": ALERT_NAME, "instance": "api-0"}
    _alertmanager(
        config,
        github_api,
        firing=True,
        instant=_instant_reply((_FIRING_LABELS, "0")),
        ranged=_range_reply((gone, ["1", "2"]), (_FIRING_LABELS, ["0", "3"])),
    )

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    text = _inputs(folders).alert.prometheus.rules[0].text
    lines = text.splitlines()
    assert lines[0] == f"{_FIRING_LABELS_TEXT} value=0 max=3 min=0"
    assert (
        lines[1]
        == 'alertname="GitHubSettingsDriftFailed", instance="api-0" value=none now max=2 min=1'
    )


def test_a_series_that_the_range_reply_does_not_hold_keeps_its_value_alone(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    other = {"__name__": "up", "alertname": ALERT_NAME, "instance": "api-2"}
    _alertmanager(
        config,
        github_api,
        firing=True,
        instant=_instant_reply((_FIRING_LABELS, "0"), (other, "1")),
        ranged=_range_reply((_FIRING_LABELS, ["0", "3"])),
    )

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    text = _inputs(folders).alert.prometheus.rules[0].text
    assert text.splitlines()[1] == 'alertname="GitHubSettingsDriftFailed", instance="api-2" value=1'


def test_the_task_holds_each_alerting_rule_of_the_name_with_its_own_series(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    first = {"__name__": "up", "alertname": ALERT_NAME, "instance": "api-0"}
    second = {"__name__": "up", "alertname": ALERT_NAME, "instance": "api-1"}

    def instant(request: httpx2.Request) -> dict[str, Any]:
        expr = request.url.params["query"]
        return _instant_reply((first, "0") if expr == "up == 0" else (second, "1"))

    def ranged(request: httpx2.Request) -> dict[str, Any]:
        expr = request.url.params["query"]
        return _range_reply((first, ["0", "3"]) if expr == "up == 0" else (second, ["1", "2"]))

    _alertmanager(
        config,
        github_api,
        firing=True,
        rules=_rules_reply(_rule(expression="up == 0"), _rule(expression="up == 1")),
        instant=instant,
        ranged=ranged,
    )

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    task = _alert_task(folders)
    rules = _inputs(folders).alert.prometheus.rules
    assert [found.expression for found in rules] == ["up == 0", "up == 1"]
    assert 'instance="api-0" value=0 max=3 min=0' in task
    assert 'instance="api-1" value=1 max=2 min=1' in task


def test_two_rules_of_one_alerting_name_share_the_one_series_limit(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)

    def many(prefix: str) -> dict[str, Any]:
        return _instant_reply(
            *(
                ({"__name__": "up", "alertname": ALERT_NAME, "instance": f"{prefix}-{i}"}, "0")
                for i in range(15)
            )
        )

    def instant(request: httpx2.Request) -> dict[str, Any]:
        return many("a" if request.url.params["query"] == "up == 0" else "b")

    _alertmanager(
        config,
        github_api,
        firing=True,
        rules=_rules_reply(_rule(expression="up == 0"), _rule(expression="up == 1")),
        instant=instant,
        ranged=_range_reply(),
    )

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    prometheus = _inputs(folders).alert.prometheus
    assert sum(len(found.text.splitlines()) for found in prometheus.rules) == 20
    assert prometheus.truncated is True


def test_a_second_rule_whose_series_the_limit_removes_is_not_called_empty(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)

    def instant(request: httpx2.Request) -> dict[str, Any]:
        if request.url.params["query"] == "up == 0":
            return _instant_reply(
                *(
                    (
                        {"__name__": "up", "alertname": ALERT_NAME, "instance": f"a-{i}"},
                        "0",
                    )
                    for i in range(CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES)
                )
            )
        return _instant_reply(({"__name__": "up", "alertname": ALERT_NAME, "instance": "b-0"}, "1"))

    _alertmanager(
        config,
        github_api,
        firing=True,
        rules=_rules_reply(_rule(expression="up == 0"), _rule(expression="up == 1")),
        instant=instant,
        ranged=_range_reply(),
    )

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    task = _alert_task(folders)
    assert "returned no series" not in task
    assert "The limits removed each series of the expression `up == 1` from this text." in task
    assert _inputs(folders).alert.prometheus.rules[1].text == ""


def test_the_prepare_prometheus_client_uses_the_stage_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[float] = []

    class Client:
        def __init__(self, base_url: str, level: Any, *, timeout: float) -> None:
            seen.append(timeout)

        def __enter__(self) -> Client:
            return self

        def __exit__(self, *args: object) -> bool:
            return False

        def rules(self) -> dict[str, Any]:
            return _rules_reply(_rule())

        def query(self, expression: str) -> dict[str, Any]:
            return _instant_reply((_FIRING_LABELS, "0"))

        def query_range(self, expression: str, **kwargs: str) -> dict[str, Any]:
            return _range_reply((_FIRING_LABELS, ["0", "3"]))

    monkeypatch.setattr(stage_plan_checks, "PrometheusClient", Client)

    alert_prometheus(_PROM_URL, ALERT_NAME, now=datetime.now(UTC))

    assert CONST_ROADMAP_STAGE_PROMETHEUS_TIMEOUT_SECONDS == 120.0
    assert seen == [120.0]


def test_the_range_read_uses_the_step_of_five_minutes_over_seven_days(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(config, github_api, firing=True)

    prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    [request] = _prometheus_reads(github_api, _PROM_RANGE)
    params = request.url.params
    start = datetime.fromisoformat(params["start"])
    end = datetime.fromisoformat(params["end"])
    assert params["step"] == "5m"
    assert end - start == timedelta(days=7)


def test_an_expression_with_no_series_selector_sends_no_range_read(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(
        config,
        github_api,
        firing=True,
        rules=_rules_reply(_rule(expression="1")),
        instant=_instant_reply(({}, "1")),
    )

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    task = _alert_task(folders)
    assert _prometheus_reads(github_api, _PROM_RANGE) == []
    assert "value=1" in task
    assert "max=" not in task


def test_a_rules_reply_with_no_rule_of_the_alert_holds_no_expression(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(
        config,
        github_api,
        firing=True,
        rules=_rules_reply(_rule(name=f"{ALERT_NAME}V2"), _rule(kind="recording")),
    )

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    task = _alert_task(folders)
    prometheus = _inputs(folders).alert.prometheus
    assert prometheus is not None
    assert prometheus.rules == ()
    assert _prometheus_reads(github_api, _PROM_QUERY) == []
    assert f"no alerting rule named `{ALERT_NAME}`" in task
    assert "MUST NOT return this item for a live read" not in task


@pytest.mark.parametrize(
    ("read", "answer"),
    [
        ("rules", httpx2.Response(500)),
        ("instant", httpx2.Response(403)),
        ("ranged", httpx2.Response(500)),
        ("rules", httpx2.Response(200, text="<html>sign in</html>")),
        (
            "instant",
            {"status": "error", "error": "parse error", "data": {"result": []}},
        ),
        ("ranged", {"status": "error", "error": "timeout", "data": {"result": []}}),
    ],
    ids=["rules-500", "instant-403", "range-500", "rules-not-json", "instant-error", "range-error"],
)
def test_a_prometheus_read_that_fails_ends_the_item_as_ci_infra_with_no_agent(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
    caplog: pytest.LogCaptureFixture,
    read: str,
    answer: dict[str, Any] | httpx2.Response,
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(config, github_api, firing=True, **{read: answer})

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        run, folders, _ = _failed_alert_prepare(store, gate_repo, tmp_path)

    assert run is not None
    assert run.exit_code is StageJobExit.EVICTED
    assert f"class={FailureClass.CI_INFRA.value} " in caplog.text
    assert json.loads((folders.state / "state.json").read_text(encoding="utf-8"))["ended"] is True
    assert (folders.work / CONST_ROADMAP_PHASE_INPUT_FILE).exists() is False
    assert (_branches(gate_repo), _opened_pulls(github_api)) == (["main"], 0)


def test_an_unset_prometheus_url_ends_the_item_as_ci_infra_with_a_message_that_names_it(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
    caplog: pytest.LogCaptureFixture,
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(config, github_api, firing=True)
    config(prometheus={"url": None})
    with pytest.raises(ConfigurationError) as raised:
        alert_prometheus(None, ALERT_NAME, now=datetime.now(UTC))

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        run, folders, _ = _failed_alert_prepare(store, gate_repo, tmp_path)

    assert "prometheus.url" in str(raised.value)
    assert run is not None
    assert run.exit_code is StageJobExit.EVICTED
    assert f"class={FailureClass.CI_INFRA.value} " in caplog.text
    assert json.loads((folders.state / "state.json").read_text(encoding="utf-8"))["ended"] is True
    assert (folders.work / CONST_ROADMAP_PHASE_INPUT_FILE).exists() is False
    assert (_branches(gate_repo), _opened_pulls(github_api)) == (["main"], 0)


def test_the_prometheus_text_is_bounded_by_the_series_limit_and_states_the_limit(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(
        config,
        github_api,
        firing=True,
        instant=_instant_reply(
            *(
                ({"__name__": "up", "alertname": ALERT_NAME, "instance": f"i-{i}"}, "0")
                for i in range(CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES + 5)
            )
        ),
        ranged=_range_reply(),
    )

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    task = _alert_task(folders)
    prometheus = _inputs(folders).alert.prometheus
    assert prometheus.truncated is True
    assert len(prometheus.rules[0].text.splitlines()) == CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES
    assert 'instance="i-19"' in task
    assert 'instance="i-20"' not in task
    assert "truncated" in task
    assert "MUST NOT return this item for a live read of a series that this text shows" in task


def test_the_prometheus_text_is_cut_to_the_character_limit_after_the_masking(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    secret = "ghp_" + "a" * 36
    _alertmanager(
        config,
        github_api,
        firing=True,
        instant=_instant_reply(
            ({"__name__": "up", "alertname": ALERT_NAME, "instance": "i-0"}, "0"),
            ({"__name__": "up", "alertname": ALERT_NAME, "token": secret}, "1"),
            (
                {
                    "__name__": "up",
                    "alertname": ALERT_NAME,
                    "instance": "x" * CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS,
                },
                "2",
            ),
        ),
        ranged=_range_reply(),
    )

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    task = _alert_task(folders)
    prometheus = _inputs(folders).alert.prometheus
    assert prometheus.truncated is True
    assert len(prometheus.rules[0].text) == CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS
    assert secret not in task
    assert secret not in prometheus.rules[0].text
    assert "truncated" in task


def test_a_prometheus_reply_that_fits_the_limits_is_not_truncated(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(config, github_api, firing=True)

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    prometheus = _inputs(folders).alert.prometheus
    assert prometheus.truncated is False
    assert len(prometheus.rules[0].text) < CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS


def test_a_secret_looking_label_value_of_a_series_is_masked_in_the_stage_input_and_the_task(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    secret = "ghp_" + "b" * 36
    _alertmanager(
        config,
        github_api,
        firing=True,
        instant=_instant_reply(({"__name__": "up", "alertname": ALERT_NAME, "token": secret}, "0")),
        ranged=_range_reply(),
    )

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)

    task = _alert_task(folders)
    prometheus = _inputs(folders).alert.prometheus
    assert secret not in task
    assert secret not in prometheus.rules[0].text
    assert "<masked-github-token>" in prometheus.rules[0].text


def test_the_agent_phase_holds_no_prometheus_url_and_calls_prometheus_no_more(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Callable[..., Path],
) -> None:
    _route_item(github_api, 1, state="open", reason=None)
    _alertmanager(config, github_api, firing=True)

    folders, _ = prepare_run(store, gate_repo, tmp_path, now=datetime.now(UTC), body=ALERT_BODY)
    after_prepare = len(_prometheus_reads(github_api))
    task = _alert_task(folders)
    text = (folders.work / CONST_ROADMAP_PHASE_INPUT_FILE).read_text(encoding="utf-8")

    assert after_prepare == 3
    assert len(_prometheus_reads(github_api)) == after_prepare
    assert _PROM_URL not in task
    assert "DEVOPS_CLI_PROMETHEUS_URL" not in task
    assert _PROM_URL not in text


def test_a_quiet_alert_with_a_merged_fix_reads_no_prometheus_rule(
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

    assert run is not None
    assert run.exit_code is StageJobExit.RESULT
    assert _prometheus_reads(github_api) == []


def test_the_stage_prepare_reads_prometheus_with_the_project_client_only() -> None:
    source = (REPO_ROOT / "src/devops_cli/roadmap/stage/stage_plan_checks.py").read_text(
        encoding="utf-8"
    )

    assert "PrometheusClient" in source
    assert "prometheus_api_client" not in source
