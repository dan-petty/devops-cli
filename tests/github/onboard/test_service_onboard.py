"""The Service `onboard` row: read-only checks, Labels and draft PR writes, and one
marker-identified onboarding issue across `service.repos` (#4664)."""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_GITHUB_APP_PRIVATE_KEY_ENV,
    CONST_OPENSPEC_CONFIG_PATH,
    CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER,
    CONST_ROADMAP_ONBOARD_ISSUE_MARKER,
    CONST_ROADMAP_REFINE_END_MARKER,
    CONST_ROADMAP_REFINE_START_MARKER,
)
from devops_cli.config.defaults import DEFAULT_ROADMAP_ONBOARD_INTERVAL_MINUTES
from devops_cli.config.settings import load_settings
from devops_cli.core.process import github_token
from devops_cli.github.onboard.model import RowState
from devops_cli.github.onboard.service_onboard import (
    _session_issue_runner,
    run_onboard_for_repo,
    run_onboard_managed_repos,
)
from devops_cli.github.session import get_github_session, reset_github_session
from devops_cli.roadmap.run import NO_MODEL_ROWS, run_due_jobs
from devops_cli.roadmap.stores.store import encode_job_record, with_record
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.github_repository import (
    APP_SETTINGS,
    REPO,
    TEMPLATE,
    TEMPLATE_BRANCH,
    OnboardHarness,
    RepositoryState,
)
from tests.support.roadmap_run import POLL_KEY, lane_table

_REFINE_SECTION = (
    f"{CONST_ROADMAP_REFINE_START_MARKER}\n## Proposed design\n\nThe design of refine.\n"
    f"{CONST_ROADMAP_REFINE_END_MARKER}"
)
_RECORD = {"Status": "New", "refine.next_step": "person"}
# The token request of the App of APP_SETTINGS (installation 42).
_MINT = "/app/installations/42/access_tokens"
# What a token of the Service asks for outside the round: the roadmap jobs' set and the reads of
# the metrics row (ADR 0059).
_SERVICE_PERMISSIONS = {
    "actions": "read",
    "administration": "read",
    "checks": "read",
    "contents": "write",
    "issues": "write",
    "metadata": "read",
    "pull_requests": "write",
    "workflows": "write",
}
# What a token of the round asks for: each read of the drift check, and the writes of the labels,
# the template pull request and the issue.
_ONBOARD_PERMISSIONS = {
    "actions": "read",
    "actions_variables": "read",
    "administration": "write",
    "checks": "read",
    "contents": "write",
    "environments": "read",
    "issues": "write",
    "metadata": "read",
    "pull_requests": "write",
    "secrets": "read",
    "workflows": "write",
}
# The two forms of a body in which other jobs wrote: the record alone, and the section of refine
# with the record.
_WITH_AND_WITHOUT_SECTION = pytest.mark.parametrize(
    "section", ["", _REFINE_SECTION], ids=["record", "section-and-record"]
)


def _post_json(harness: OnboardHarness, path_suffix: str) -> list[dict[str, Any]]:
    return [
        json.loads(req.content)
        for req in harness.api.sent
        if req.method == "POST" and req.url.path.endswith(path_suffix)
    ]


def _patch_json(harness: OnboardHarness, path_suffix: str) -> list[dict[str, Any]]:
    return [
        json.loads(req.content)
        for req in harness.api.sent
        if req.method == "PATCH" and req.url.path.endswith(path_suffix)
    ]


def _as_other_jobs_write(report: str, section: str) -> str:
    """The body of the onboarding issue after intake and refine wrote in it: the report, the
    section of refine when `section` holds one, and the roadmap record at the end."""
    text = f"{report.rstrip()}\n\n{section}" if section else report
    return with_record(text, encode_job_record({}, _RECORD))


def test_onboard_row_lives_on_status_lane_without_clone() -> None:
    row = next(row for row in NO_MODEL_ROWS if row.name == "onboard")

    assert (row.needs_clone, row.first_run_due, row.interval) == (
        False,
        True,
        timedelta(minutes=DEFAULT_ROADMAP_ONBOARD_INTERVAL_MINUTES),
    )


def test_managed_repos_run_once_per_configured_repository(
    onboard_github: OnboardHarness, config: Any
) -> None:
    second_repo = "example-org/worker"
    second_state = RepositoryState(second_repo)
    second_state.onboard(release_flow=True)
    onboard_github.api.serve(second_state.answer)
    config(
        service={
            "repos": [REPO, second_repo],
            "webhook_url": "https://webhooks.example.com/github",
            "github_app": APP_SETTINGS,
        },
        github={
            "template_repository": "example-org/templates",
            "release_app_client_id": "Iv23example",
        },
    )

    results = run_onboard_managed_repos(
        session=get_github_session(),
        settings=load_settings(),
        workdir=onboard_github.workdir,
    )

    assert [item.repo for item in results] == [REPO, second_repo]
    assert len(results) == 2


def test_missing_dependencies_create_labels_draft_pr_and_issue_keeping_agents_and_no_settings_writes(
    onboard_github: OnboardHarness,
) -> None:
    tree = onboard_github.state.commits[onboard_github.state.refs["main"]]
    custom_agents = "# custom agent instructions\nKeep local rules.\n"
    tree["AGENTS.md"] = custom_agents

    result = run_onboard_for_repo(
        REPO,
        session=get_github_session(),
        settings=load_settings(),
        workdir=onboard_github.workdir,
    )

    writes = onboard_github.writes()
    pulls = _post_json(onboard_github, "/pulls")
    issues = _post_json(onboard_github, "/issues")
    label_writes = [w for w in writes if w == f"POST /repos/{REPO}/labels"]
    issue_writes = [w for w in writes if w == f"POST /repos/{REPO}/issues"]

    assert CONST_OPENSPEC_CONFIG_PATH in result.missing_dependencies
    assert result.kept_files == ("AGENTS.md",)
    assert label_writes
    assert len(pulls) == 1
    assert pulls[0]["draft"] is True
    assert len(issue_writes) == 1
    assert CONST_ROADMAP_ONBOARD_ISSUE_MARKER in issues[0]["body"]
    assert not any(
        "check-runs" in str(req.url) or "statuses" in str(req.url)
        for req in onboard_github.api.sent
    )
    assert not any(w.startswith(f"PATCH /repos/{REPO}") and "/issues/" not in w for w in writes)
    assert not any("rulesets" in w and w.startswith(("POST", "PUT", "PATCH")) for w in writes)
    assert not onboard_github.state.graphql
    assert not any(
        entry["path"] == "AGENTS.md"
        for tree_req in _post_json(onboard_github, "/git/trees")
        for entry in tree_req["tree"]
    )
    assert tree["AGENTS.md"] == custom_agents


def test_a_round_with_the_write_pass_sends_no_qdrant_request(
    onboard_github: OnboardHarness,
) -> None:
    """The Service holds no Qdrant key (#6518), so Qdrant refuses each read of its round
    (#9277). The check pass, the write pass and the re-read send none."""
    onboard_github.qdrant.calls.clear()

    run_onboard_for_repo(
        REPO,
        session=get_github_session(),
        settings=load_settings(),
        workdir=onboard_github.workdir,
    )

    pulls = _post_json(onboard_github, "/pulls")
    assert len(pulls) == 1
    assert pulls[0]["draft"] is True
    assert onboard_github.qdrant.calls == []


def test_second_unchanged_round_sends_zero_writes_and_changed_rows_patch_issue(
    onboard_github: OnboardHarness,
) -> None:
    session = get_github_session()
    settings = load_settings()

    first = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )
    onboard_github.api.sent.clear()

    second = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )
    assert onboard_github.writes() == []
    assert second.issue_number == first.issue_number
    assert second.issue_action == "none"

    # Change missing dependency state on GitHub: fix repository settings so missing rows shrink.
    onboard_github.state.onboard(release_flow=True)
    onboard_github.state.commits[onboard_github.state.refs["main"]].pop(CONST_OPENSPEC_CONFIG_PATH)
    onboard_github.api.sent.clear()

    third = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )
    writes = onboard_github.writes()

    assert third.issue_number == first.issue_number
    assert third.issue_action == "updated"
    assert f"PATCH /repos/{REPO}/issues/{first.issue_number}" in writes
    assert f"POST /repos/{REPO}/issues" not in writes


@_WITH_AND_WITHOUT_SECTION
def test_an_unchanged_report_sends_no_write_after_other_jobs_wrote_in_the_issue(
    onboard_github: OnboardHarness, section: str
) -> None:
    session = get_github_session()
    settings = load_settings()
    first = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )
    assert first.issue_number is not None
    issue = onboard_github.state.issues[first.issue_number - 1]
    issue["body"] = _as_other_jobs_write(issue["body"], section)
    onboard_github.api.sent.clear()

    second = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )

    assert onboard_github.writes() == []
    assert (second.issue_number, second.issue_action) == (first.issue_number, "none")


@_WITH_AND_WITHOUT_SECTION
def test_a_changed_report_keeps_what_other_jobs_wrote_in_the_issue(
    onboard_github: OnboardHarness, section: str
) -> None:
    session = get_github_session()
    settings = load_settings()
    first = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )
    assert first.issue_number is not None
    issue = onboard_github.state.issues[first.issue_number - 1]
    old_report = issue["body"]
    # The missing rows of the repository change, so the next round writes a new report.
    onboard_github.state.onboard(release_flow=True)
    onboard_github.state.commits[onboard_github.state.refs["main"]].pop(CONST_OPENSPEC_CONFIG_PATH)
    run_onboard_for_repo(REPO, session=session, settings=settings, workdir=onboard_github.workdir)
    new_report = issue["body"]
    assert new_report != old_report
    # The issue holds the old report again, with the text that the other jobs wrote.
    issue["body"] = _as_other_jobs_write(old_report, section)
    onboard_github.api.sent.clear()

    changed = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )

    assert changed.issue_action == "updated"
    rest_writes = [w for w in onboard_github.writes() if w != "POST /graphql"]
    assert rest_writes == [f"PATCH /repos/{REPO}/issues/{first.issue_number}"]
    assert issue["body"] == _as_other_jobs_write(new_report, section)


def test_complete_repository_sends_zero_writes(onboard_github: OnboardHarness, config: Any) -> None:
    onboard_github.state.onboard(release_flow=True)
    config(
        service={
            "repos": [REPO],
            "webhook_url": "https://webhooks.example.com/github",
            "github_app": APP_SETTINGS,
        },
        github={
            "template_repository": "example-org/templates",
            "release_app_client_id": "Iv23example",
        },
    )
    onboard_github.api.sent.clear()

    result = run_onboard_for_repo(
        REPO,
        session=get_github_session(),
        settings=load_settings(),
        workdir=onboard_github.workdir,
    )

    assert onboard_github.writes() == []
    assert result.issue_number is None
    assert result.issue_action == "none"


def test_a_clean_round_closes_the_marked_issue_with_one_comment(
    onboard_github: OnboardHarness,
) -> None:
    session = get_github_session()
    settings = load_settings()
    first = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )
    assert first.issue_number is not None
    number = first.issue_number
    onboard_github.state.merge_template_pull()
    onboard_github.state.onboard(release_flow=True)
    onboard_github.api.sent.clear()

    result = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )

    assert onboard_github.writes() == [
        f"POST /repos/{REPO}/issues/{number}/comments",
        f"PATCH /repos/{REPO}/issues/{number}",
    ]
    from devops_cli.roadmap.stores.comment_registry import parse_key_line

    posted_comments = _post_json(onboard_github, f"/issues/{number}/comments")
    assert len(posted_comments) == 1
    assert parse_key_line(posted_comments[0]["body"]) is not None
    assert posted_comments[0]["body"].rsplit("\n", 1)[0] == (
        "<!-- devops roadmap onboard -->\n"
        "The Service onboarding round found no missing row and no person step."
    )
    assert _patch_json(onboard_github, f"/issues/{number}") == [
        {"state": "closed", "state_reason": "completed"}
    ]
    assert (result.issue_number, result.issue_action) == (number, "closed")
    assert onboard_github.state.issues[number - 1]["state"] == "closed"


def test_the_round_after_the_close_sends_no_write(onboard_github: OnboardHarness) -> None:
    session = get_github_session()
    settings = load_settings()
    first = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )
    assert first.issue_number is not None
    number = first.issue_number
    onboard_github.state.merge_template_pull()
    onboard_github.state.onboard(release_flow=True)
    closed = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )
    assert closed.issue_action == "closed"
    onboard_github.api.sent.clear()

    result = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )

    assert onboard_github.writes() == []
    assert (result.issue_number, result.issue_action) == (None, "none")
    assert len(onboard_github.state.comments) == 1
    assert onboard_github.state.issues[number - 1]["state"] == "closed"


def test_a_person_step_keeps_the_marked_issue_open(onboard_github: OnboardHarness) -> None:
    session = get_github_session()
    settings = load_settings()
    first = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )
    assert first.issue_number is not None
    number = first.issue_number
    onboard_github.state.merge_template_pull()
    onboard_github.state.onboard(release_flow=True)
    onboard_github.state.installed = False
    onboard_github.api.sent.clear()

    result = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )

    assert not [
        body for body in _patch_json(onboard_github, f"/issues/{number}") if "state" in body
    ]
    assert _post_json(onboard_github, "/comments") == []
    assert (result.issue_number, result.issue_action) == (number, "updated")
    assert onboard_github.state.issues[number - 1]["state"] == "open"


def test_an_open_issue_without_the_marker_stays_open(onboard_github: OnboardHarness) -> None:
    onboard_github.state.onboard(release_flow=True)
    onboard_github.state.issues.append(
        {
            "number": 1,
            "state": "open",
            "title": "A repository issue",
            "body": "This issue holds no onboarding marker.\n",
            "labels": [],
        }
    )
    onboard_github.api.sent.clear()

    result = run_onboard_for_repo(
        REPO,
        session=get_github_session(),
        settings=load_settings(),
        workdir=onboard_github.workdir,
    )

    assert onboard_github.writes() == []
    assert (result.issue_number, result.issue_action) == (None, "none")
    assert onboard_github.state.issues[0]["state"] == "open"


def test_an_open_issue_that_quotes_the_marker_stays_open_and_unedited(
    onboard_github: OnboardHarness,
) -> None:
    """A work item that quotes the marker after other text is no onboarding issue (#9124), as
    `is_onboarding_issue` says (#8469): a clean round neither edits nor closes it."""
    onboard_github.state.onboard(release_flow=True)
    body = f"The row matches `{CONST_ROADMAP_ONBOARD_ISSUE_MARKER}` anywhere in a body.\n"
    onboard_github.state.issues.append(
        {"number": 1, "state": "open", "title": "A bug report", "body": body, "labels": []}
    )
    onboard_github.api.sent.clear()

    result = run_onboard_for_repo(
        REPO,
        session=get_github_session(),
        settings=load_settings(),
        workdir=onboard_github.workdir,
    )

    assert onboard_github.writes() == []
    assert (result.issue_number, result.issue_action) == (None, "none")
    assert onboard_github.state.issues[0]["state"] == "open"
    assert onboard_github.state.issues[0]["body"] == body


def test_onboarding_issue_redacts_secrets_and_lists_person_steps(
    onboard_github: OnboardHarness, config: Any
) -> None:
    secret_token = "ghp_1234567890abcdefghijklmnopqrstuvwxyz1234"
    onboard_github.state.installed = False
    onboard_github.state.reasons = []
    config(
        service={
            "repos": [REPO],
            "webhook_url": "https://service.example.com/hooks",
            "github_app": APP_SETTINGS,
        },
        github={
            "template_repository": "example-org/templates",
            "release_app_client_id": "Iv23example",
        },
    )
    onboard_github.state.app_hook_config = {
        "url": "https://other.example.com/hook",
        "content_type": "json",
        "secret": secret_token,
    }

    result = run_onboard_for_repo(
        REPO,
        session=get_github_session(),
        settings=load_settings(),
        workdir=onboard_github.workdir,
    )

    body = onboard_github.state.issues[result.issue_number - 1]["body"]
    assert "App check" in body or "Webhook" in body
    assert "Settings > Applications" in body
    assert secret_token not in body


def test_onboarding_issue_places_agent_steps_before_person_steps() -> None:
    """`## Agent steps` renders before `## Person steps` in onboarding issue bodies (#8262)."""
    from devops_cli.github.onboard.model import AgentStep, PersonStep
    from devops_cli.github.onboard.service_onboard import _render_onboarding_issue

    body = _render_onboarding_issue(
        (),
        (PersonStep("Install app", "DOC"),),
        kept_files=(),
        agent_steps=(
            AgentStep(
                text="Open PR",
                command="devops pr create",
                limit="1 pull request",
                review="a second agent checks it",
                document="DOC",
            ),
        ),
    )
    assert body.index("## Agent steps") < body.index("## Person steps")


def test_unreadable_baseline_does_not_fail_row_and_sends_only_issue(
    onboard_github: OnboardHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_which = shutil.which
    monkeypatch.setattr(
        shutil,
        "which",
        lambda name, *a, **k: None if name == "copier" else real_which(name, *a, **k),
    )

    result = run_onboard_for_repo(
        REPO,
        session=get_github_session(),
        settings=load_settings(),
        workdir=onboard_github.workdir,
    )

    writes = onboard_github.writes()
    assert result.issue_number is not None
    body = onboard_github.state.issues[result.issue_number - 1]["body"]
    assert "uv tool install copier" in body
    assert not any("/labels" in w or "/pulls" in w for w in writes)


def test_the_round_asks_for_the_token_of_the_onboard_rows(
    onboard_github: OnboardHarness, onboard_app_key: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As the App, the round reads the rows as the drift check reads them: GitHub gives the Code
    Quality setup and the bypass actors only to Administration write, and the environments and
    their secrets only to Environments read and Secrets read. The round also writes the labels, the
    template pull request with its workflow files and the issue. So each token of the round asks
    for that set, and a request after the round asks for the set of the Service again (#7785)."""
    monkeypatch.setenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, onboard_app_key)
    reset_github_session()
    expires_at = (datetime.now(UTC) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    onboard_github.api.route(
        "POST",
        _MINT,
        github_json({"token": "ghs_onboard", "expires_at": expires_at}, status=201),
        github_json({"token": "ghs_service", "expires_at": expires_at}, status=201),
    )

    run_onboard_for_repo(
        REPO,
        session=get_github_session(),
        settings=load_settings(),
        workdir=onboard_github.workdir,
    )
    github_token()

    asked = [
        json.loads(req.content)["permissions"]
        for req in onboard_github.api.sent
        if req.url.path == _MINT
    ]
    assert asked == [_ONBOARD_PERMISSIONS, _SERVICE_PERMISSIONS]


def test_due_table_runs_onboard_row_for_managed_repo(
    onboard_github: OnboardHarness,
    config: Any,
    tmp_path: Path,
) -> None:
    onboard_github.state.onboard(release_flow=True)
    config(
        service={
            "repos": [REPO],
            "webhook_url": "https://webhooks.example.com/github",
            "github_app": APP_SETTINGS,
        },
        github={
            "template_repository": "example-org/templates",
            "release_app_client_id": "Iv23example",
        },
    )
    onboard_row = next(row for row in NO_MODEL_ROWS if row.name == "onboard")
    store = InMemoryRoadmapStore()

    ran = run_due_jobs(
        REPO,
        store,
        {POLL_KEY: 1},
        table=lane_table(NO_MODEL_ROWS, onboard=onboard_row.runner),
        data_dir=tmp_path,
    )

    assert "onboard" in ran
    assert onboard_github.writes() == []


def test_the_template_repository_gets_labels_and_no_template_pull_request(
    onboard_github: OnboardHarness,
) -> None:
    """The write pass of the Service skips row 9 of the template repository (#7873)."""
    state = onboard_github.state
    state.repo = TEMPLATE
    state.payload.update(full_name=TEMPLATE, name=TEMPLATE.partition("/")[2])

    result = run_onboard_for_repo(
        TEMPLATE,
        session=get_github_session(),
        settings=load_settings(),
        workdir=onboard_github.workdir,
    )

    writes = onboard_github.writes()
    assert f"POST /repos/{TEMPLATE}/labels" in writes
    assert not [write for write in writes if "/git/" in write or "/pulls" in write]
    assert next(row for row in result.report.rows if row.number == 9).state is RowState.SKIPPED
    assert "Template pull request" not in state.issues[0]["body"]


def test_a_leaf_repository_gets_labels_and_no_template_pull_request(
    onboard_github: OnboardHarness, config: Any
) -> None:
    """The write pass of the Service skips row 9 of a leaf repository (#10498)."""
    config(
        service={"repos": [REPO], "github_app": APP_SETTINGS},
        github={
            "template_repository": TEMPLATE,
            "release_app_client_id": "Iv23example",
            "leaf_repositories": [REPO],
        },
    )

    result = run_onboard_for_repo(
        REPO,
        session=get_github_session(),
        settings=load_settings(),
        workdir=onboard_github.workdir,
    )

    writes = onboard_github.writes()
    assert f"POST /repos/{REPO}/labels" in writes
    assert not [write for write in writes if "/git/" in write or "/pulls" in write]
    assert next(row for row in result.report.rows if row.number == 9).state is RowState.SKIPPED
    assert "Template pull request" not in onboard_github.state.issues[0]["body"]


def test_the_write_pass_keeps_a_differing_file_that_the_repository_owns(
    onboard_github: OnboardHarness,
) -> None:
    """The template branch of the Service holds the owned file of the default branch (#7873)."""
    state = onboard_github.state
    state.commits["c0"] = {**state.commits["c0"], ".pre-commit-config.yaml": "repos: [own]\n"}

    result = run_onboard_for_repo(
        REPO,
        session=get_github_session(),
        settings=load_settings(),
        workdir=onboard_github.workdir,
    )

    branch = state.commits[state.refs[TEMPLATE_BRANCH]]
    assert branch[".pre-commit-config.yaml"] == "repos: [own]\n"
    assert result.kept_files == (".pre-commit-config.yaml",)


def test_open_fence_in_rendered_report_with_record_sends_no_second_write(
    onboard_github: OnboardHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An open code fence in the rendered report is closed before comparing so a round with an
    existing record does not re-PATCH the issue (#8221)."""
    from devops_cli.github.onboard import service_onboard

    open_report = f"{CONST_ROADMAP_ONBOARD_ISSUE_MARKER}\n\n```yaml\na: 1\n"
    monkeypatch.setattr(
        service_onboard, "_render_onboarding_issue", lambda *args, **kwargs: open_report
    )
    session = get_github_session()
    settings = load_settings()
    first = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )
    assert first.issue_number is not None
    issue = onboard_github.state.issues[first.issue_number - 1]
    issue["body"] = with_record(open_report, encode_job_record({}, _RECORD))
    onboard_github.api.sent.clear()

    second = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )

    assert (second.issue_number, second.issue_action) == (first.issue_number, "none")
    assert onboard_github.writes() == []


def test_record_mark_added_after_listing_survives_changed_report_write(
    onboard_github: OnboardHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A record mark written by another writer between listing and write survives the PATCH (#8221)."""
    from devops_cli.github.onboard import service_onboard

    session = get_github_session()
    settings = load_settings()
    first = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )
    assert first.issue_number is not None
    issue = onboard_github.state.issues[first.issue_number - 1]
    onboard_github.state.onboard(release_flow=True)
    onboard_github.state.commits[onboard_github.state.refs["main"]].pop(CONST_OPENSPEC_CONFIG_PATH)

    real_find = service_onboard._find_open_onboarding_issue

    def find_and_race(sess: Any, repo: str) -> dict[str, Any] | None:
        listed = real_find(sess, repo)
        if listed is not None:
            issue["body"] = with_record(
                issue["body"], encode_job_record({}, {**_RECORD, "stage.pr": "99"})
            )
        return listed

    monkeypatch.setattr(service_onboard, "_find_open_onboarding_issue", find_and_race)
    onboard_github.api.sent.clear()

    updated = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )

    assert updated.issue_action == "updated"
    patches = _patch_json(onboard_github, f"/issues/{first.issue_number}")
    assert len(patches) == 1
    assert '"stage.pr": "99"' in patches[0]["body"]


def test_person_text_below_report_survives_changed_report(
    onboard_github: OnboardHarness,
) -> None:
    """Text added by a person between the end marker and the first job block stays in the body
    when the report changes (#8221)."""
    session = get_github_session()
    settings = load_settings()
    first = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )
    assert first.issue_number is not None
    issue = onboard_github.state.issues[first.issue_number - 1]
    old_report = issue["body"]
    assert CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER in old_report
    onboard_github.state.onboard(release_flow=True)
    onboard_github.state.commits[onboard_github.state.refs["main"]].pop(CONST_OPENSPEC_CONFIG_PATH)
    person_line = "Person note: keep this line above the refine section."
    issue["body"] = with_record(
        f"{old_report.rstrip()}\n\n{person_line}\n\n{_REFINE_SECTION}",
        encode_job_record({}, _RECORD),
    )
    onboard_github.api.sent.clear()

    updated = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )

    assert updated.issue_action == "updated"
    patches = _patch_json(onboard_github, f"/issues/{first.issue_number}")
    assert len(patches) == 1
    written_body = patches[0]["body"]
    assert written_body.index(CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER) < written_body.index(
        person_line
    )
    assert written_body.index(person_line) < written_body.index(CONST_ROADMAP_REFINE_START_MARKER)


def test_open_issue_without_end_marker_migrates_with_end_marker_on_changed_report(
    onboard_github: OnboardHarness,
) -> None:
    """An open onboarding issue created before the end marker migrates to include it on the next
    changed report (#8221)."""
    session = get_github_session()
    settings = load_settings()
    first = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )
    assert first.issue_number is not None
    issue = onboard_github.state.issues[first.issue_number - 1]
    legacy_report = issue["body"].replace(f"\n\n{CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER}", "")
    assert CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER not in legacy_report
    issue["body"] = with_record(
        f"{legacy_report.rstrip()}\n\n{_REFINE_SECTION}", encode_job_record({}, _RECORD)
    )
    onboard_github.state.onboard(release_flow=True)
    onboard_github.state.commits[onboard_github.state.refs["main"]].pop(CONST_OPENSPEC_CONFIG_PATH)
    onboard_github.api.sent.clear()

    updated = run_onboard_for_repo(
        REPO, session=session, settings=settings, workdir=onboard_github.workdir
    )

    assert updated.issue_action == "updated"
    patches = _patch_json(onboard_github, f"/issues/{first.issue_number}")
    assert len(patches) == 1
    written_body = patches[0]["body"]
    assert CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER in written_body
    assert written_body.index(CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER) < written_body.index(
        CONST_ROADMAP_REFINE_START_MARKER
    )


def test_session_runner_translates_github_operation_error_to_nonzero_exit(
    github_api: GitHubApiFake,
) -> None:
    """`_session_issue_runner` converts `GitHubOperationError` to exit 1 with HTTP stderr."""
    github_api.route(
        "PATCH",
        f"/repos/{REPO}/issues/999",
        github_json({"message": "Not Found"}, status=404),
    )
    runner = _session_issue_runner(get_github_session())
    result = runner(
        ["api", "-X", "PATCH", f"repos/{REPO}/issues/999"],
        input='{"body": "updated"}',
    )
    assert (result.returncode, f"repos/{REPO}/issues/999" in result.stderr) == (1, True)
