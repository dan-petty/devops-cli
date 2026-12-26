"""The rows of `devops repos onboard` over one repository of a fake GitHub (#6773)."""

from __future__ import annotations

import copy
import json
import logging
import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml

from devops_cli.ai.rag.indexer import rag_collection_name
from devops_cli.config.constants import (
    CONST_OPENSPEC_CONFIG_PATH,
    CONST_ROADMAP_WEBHOOK_EVENTS,
)
from devops_cli.config.settings import GitHubConfig, load_settings
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.github.onboard.drift import DriftState, drift_counts
from devops_cli.github.onboard.model import (
    DOC_COPIER,
    DOC_SECRETS,
    OnboardOptions,
    OnboardReport,
    Row,
    RowState,
)
from devops_cli.github.onboard.routes import ROUTES
from devops_cli.github.onboard.run import onboard_repository, render_report
from devops_cli.github.repo_ref import RepoRef
from devops_cli.github.session import get_github_session
from tests.support.fakes.embeddings import FakeEmbedder
from tests.support.fakes.process import ProcessAnswer
from tests.support.fakes.qdrant import seed_chunk
from tests.support.github_repository import (
    CHECK_NAME,
    CLIENT_ID,
    QUALITY_RULESET,
    RELEASE_KEY,
    REPO,
    TEMPLATE,
    TEMPLATE_BRANCH,
    TEMPLATE_TAG,
    WEBHOOK_URL,
    Environment,
    OnboardHarness,
)

P = RowState.PRESENT
# The App ID of GitHub Actions in a check run.
_ACTIONS = 15368


def _run(
    harness: OnboardHarness, *, confirm: bool = False, repo: str = REPO, **options: Any
) -> OnboardReport:
    """One run of the rows over `repo`, as the command runs them."""
    chosen = OnboardOptions(repo=RepoRef(repo), confirm=confirm, workdir=harness.workdir, **options)
    return onboard_repository(chosen, session=get_github_session(), settings=load_settings())


def _states(report: OnboardReport) -> dict[int, RowState]:
    return {row.number: row.state for row in report.rows}


def _row(report: OnboardReport, number: int) -> Any:
    return next(row for row in report.rows if row.number == number)


def _store_hook_secret(harness: OnboardHarness) -> None:
    """The App webhook configured for the Service URL."""
    harness.state.app_hook_config = {
        "url": WEBHOOK_URL,
        "content_type": "json",
        "secret": "********",
    }


def _onboarded(harness: OnboardHarness, config: Any) -> None:
    """REPO as a confirmed run leaves it, with its template pull request merged."""
    harness.state.onboard(release_flow=True)
    _store_hook_secret(harness)
    config(service={"repos": [REPO]})
    infra_repos = load_settings().infra.repos
    if infra_repos and infra_repos[0].path is not None:
        _seed_overrides_tree(harness, infra_repos[0].path / "k8s", [REPO])


def test_a_second_confirmed_run_on_a_new_repository_writes_nothing(
    onboard_github: OnboardHarness, infra_checkout: Path, config: Any
) -> None:
    harness = onboard_github
    harness.state.code_quality = {"state": "not-configured"}

    first = _run(harness, confirm=True)

    assert _states(first) == {
        0: P,
        3: RowState.APPLIED,
        4: RowState.APPLIED,
        6: RowState.APPLIED,
        7: P,
        8: RowState.APPLIED,
        9: RowState.APPLIED,
        10: RowState.APPLIED,
        11: RowState.APPLIED,
        12: P,
        13: RowState.APPLIED,
        14: RowState.SKIPPED,
        15: P,
        16: RowState.WAITING,
    }, render_report(first)
    assert first.failing is False
    assert harness.state.graphql == ["markPullRequestReadyForReview"]
    assert any(
        call.argv[:3] == ("gh", "pr", "merge") and "--auto" in call.argv and "--squash" in call.argv
        for call in harness.processes.calls
    )
    assert yaml.safe_load(config().read_text())["service"]["repos"] == [REPO]
    assert len(harness.calls("push-secrets")) == len(harness.calls("deploy-stack")) == 1

    harness.state.merge_template_pull()
    _seed_overrides_tree(harness, infra_checkout, [REPO])
    harness.api.sent.clear()
    calls = len(harness.processes.calls)

    second = _run(harness, confirm=True)

    assert harness.writes() == [], render_report(second)
    assert {row.state for row in second.rows} <= {
        P,
        RowState.NOT_AVAILABLE,
        RowState.SKIPPED,
    }, render_report(second)
    assert _row(second, 16).state is P
    assert second.failing is False
    later = [" ".join(call.argv) for call in harness.processes.calls[calls:]]
    assert not any(
        "PUT" in argv or "push-secrets" in argv or "deploy-stack" in argv for argv in later
    ), later


def test_a_plan_of_a_new_repository_sends_only_gets_and_names_each_change(
    onboard_github: OnboardHarness,
) -> None:
    report = _run(onboard_github)

    assert {request.method for request in onboard_github.api.sent} == {"GET"}
    assert onboard_github.calls("--vcs-ref")[0].argv[3] == TEMPLATE_TAG
    template_files = f"/repos/{TEMPLATE}/contents/"
    assert not any(template_files in request.url.path for request in onboard_github.api.sent), (
        "the render is the one read of the template: no settings file and no schema (ADR 0041)"
    )
    assert report.failing is True
    assert _row(report, 3).state is RowState.PENDING
    assert "immutable_releases: true" in _row(report, 3).changes
    assert _row(report, 9).changes[0].startswith("add ")
    assert _row(report, 6).state is RowState.PENDING
    assert onboard_github.calls("push-secrets") == []


def test_an_onboarded_repository_plans_no_change(
    onboard_github: OnboardHarness, config: Any
) -> None:
    _onboarded(onboard_github, config)

    report = _run(onboard_github)

    assert report.failing is False, render_report(report)
    assert {request.method for request in onboard_github.api.sent} == {"GET"}
    assert report.person_steps == ()
    assert render_report(report).endswith("Person steps: none.")
    assert _row(report, 16).state is P


def test_a_plan_with_an_invalid_openspec_row_reports_drift(
    onboard_github: OnboardHarness, config: Any
) -> None:
    _onboarded(onboard_github, config)
    tree = onboard_github.state.commits[onboard_github.state.refs["main"]]
    tree[CONST_OPENSPEC_CONFIG_PATH] = "schema: another\n"

    report = _run(onboard_github)

    assert _row(report, 16).state is RowState.INVALID
    counts = drift_counts(report)
    assert _row(report, 9).state is P, "row 9 keeps a differing file of the repository"
    assert counts.drift == 1
    assert counts.not_readable == 0
    assert counts.state is DriftState.DRIFT


def test_the_release_key_reaches_no_output_log_or_argv(
    onboard_github: OnboardHarness, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    key_file = tmp_path / "release.pem"
    known = RELEASE_KEY.splitlines()[1]
    key_file.write_text(RELEASE_KEY, encoding="utf-8")
    caplog.set_level(logging.DEBUG)

    report = _run(onboard_github, confirm=True, release_key_file=key_file)

    upload = next(call for call in onboard_github.processes.calls if "PUT" in call.argv)
    assert upload.argv[4].endswith("/environments/release/secrets/RELEASE_APP_PRIVATE_KEY")
    assert "encrypted_value" in str(upload.stdin)
    seen = [
        render_report(report),
        caplog.text,
        *(" ".join(c.argv) for c in onboard_github.processes.calls),
    ]
    seen.append(str(upload.stdin))
    assert not any(known in text or RELEASE_KEY in text for text in seen)


@pytest.mark.parametrize("release_flow", [None, True], ids=["no flag", "--release-flow"])
def test_a_private_repository_on_the_free_plan_gets_no_release_flow(
    onboard_github: OnboardHarness, release_flow: bool | None
) -> None:
    onboard_github.state.private = True
    onboard_github.state.rulesets_forbidden = True
    onboard_github.state.payload.update(private=True, visibility="private")

    report = _run(onboard_github, confirm=True, release_flow=release_flow)

    assert onboard_github.calls("release_flow=false")
    assert [_row(report, n).state for n in (6, 10)] == [RowState.SKIPPED] * 2
    assert not any(
        "environments" in write or "rulesets" in write for write in onboard_github.writes()
    )
    assert any("Free plan" in step.text for step in report.person_steps)


def test_an_app_that_is_not_installed_is_a_person_step(
    onboard_github: OnboardHarness,
) -> None:
    onboard_github.state.installed = False

    report = _run(onboard_github, confirm=True)

    assert _row(report, 7).state is RowState.PERSON
    assert any("example-service" in step.text for step in report.person_steps)
    assert not any(
        "installation" in str(request.url) and request.method == "PUT"
        for request in onboard_github.api.sent
    )


def test_a_flag_that_differs_from_the_answers_file_is_refused(
    onboard_github: OnboardHarness, config: Any
) -> None:
    _onboarded(onboard_github, config)

    with pytest.raises(DevOpsCLIError) as raised:
        _run(onboard_github, confirm=True, scopes=("worker",))

    assert (raised.value.error_code, raised.value.exit_code) == (
        "ONBOARD_ANSWER_DIFFERS",
        2,
    )
    assert "--scope" in raised.value.message
    assert onboard_github.writes() == []


# The protection of the environment `release` of the OpenTofu module, and its one policy.
_CUSTOM_POLICIES = {"protected_branches": False, "custom_branch_policies": True}
_MAIN_POLICY = {"id": 1, "name": "main", "type": "branch"}


def _release_environment(
    harness: OnboardHarness,
    *secrets: str,
    policy: dict[str, bool] | None = _CUSTOM_POLICIES,
    policies: tuple[dict[str, Any], ...] = (_MAIN_POLICY,),
) -> None:
    """The environment `release` with `secrets`, by default as the OpenTofu module creates it."""
    harness.state.environments["release"] = Environment(
        deployment_branch_policy=copy.deepcopy(policy),
        policies=[dict(item) for item in policies],
        secrets=set(secrets),
        variables={"RELEASE_APP_CLIENT_ID": CLIENT_ID},
    )


@pytest.mark.parametrize(
    ("held", "rotate"),
    [((), False), (("RELEASE_APP_PRIVATE_KEY",), True)],
    ids=["missing", "rotate"],
)
def test_row_6_seals_the_release_key_into_the_environment_of_the_opentofu_root(
    onboard_github: OnboardHarness, held: tuple[str, ...], rotate: bool
) -> None:
    _release_environment(onboard_github, *held)

    report = _run(onboard_github, confirm=True, only=frozenset({6}), rotate_release_key=rotate)

    assert _states(report) == {6: RowState.APPLIED}, render_report(report)
    assert "RELEASE_APP_PRIVATE_KEY" in onboard_github.state.environments["release"].secrets
    assert any(
        call.argv[4].endswith("/environments/release/secrets/RELEASE_APP_PRIVATE_KEY")
        for call in onboard_github.calls("PUT")
    )
    assert onboard_github.writes() == ["POST /repos/example-org/app/environments/release/variables"]


def test_row_6_is_present_when_the_environment_holds_the_release_key(
    onboard_github: OnboardHarness,
) -> None:
    _release_environment(onboard_github, "RELEASE_APP_PRIVATE_KEY")

    report = _run(onboard_github, only=frozenset({6}))

    assert _states(report) == {6: P}, render_report(report)


@pytest.mark.parametrize("confirm", [False, True], ids=["plan", "confirm"])
def test_row_6_gives_the_opentofu_step_when_the_release_environment_is_missing(
    onboard_github: OnboardHarness, confirm: bool
) -> None:
    onboard_github.state.environments = {}

    report = _run(onboard_github, confirm=confirm, only=frozenset({6}))

    row = _row(report, 6)
    assert row.state is RowState.PERSON, render_report(report)
    assert row.reason == "the environment release does not exist"
    assert [step.command for step in row.agent_steps] == ["devops tf converge <root>"]
    assert REPO in row.agent_steps[0].text
    assert onboard_github.calls("PUT") == []
    assert onboard_github.writes() == []


@pytest.mark.parametrize(
    ("policy", "policies"),
    [
        (None, ()),
        ({"protected_branches": True, "custom_branch_policies": False}, ()),
        (_CUSTOM_POLICIES, ()),
        (_CUSTOM_POLICIES, (_MAIN_POLICY, {"id": 2, "name": "dev/*", "type": "branch"})),
        (_CUSTOM_POLICIES, ({"id": 1, "name": "*", "type": "branch"},)),
        (_CUSTOM_POLICIES, ({"id": 1, "name": "main", "type": "tag"},)),
    ],
    ids=["no-policy", "protected-branches", "no-branch", "extra-branch", "other-branch", "tag"],
)
@pytest.mark.parametrize(
    ("held", "rotate"),
    [((), False), (("RELEASE_APP_PRIVATE_KEY",), True)],
    ids=["missing", "rotate"],
)
def test_row_6_seals_no_key_into_an_environment_that_other_branches_reach(
    onboard_github: OnboardHarness,
    policy: dict[str, bool] | None,
    policies: tuple[dict[str, Any], ...],
    held: tuple[str, ...],
    rotate: bool,
) -> None:
    _release_environment(onboard_github, *held, policy=policy, policies=policies)

    report = _run(onboard_github, confirm=True, only=frozenset({6}), rotate_release_key=rotate)

    row = _row(report, 6)
    assert row.state is RowState.PERSON, render_report(report)
    assert "does not limit deployment to the branch main" in str(row.reason)
    assert [step.command for step in row.agent_steps] == ["devops tf converge <root>"]
    assert onboard_github.calls("PUT") == []
    assert onboard_github.writes() == []


def test_row_6_skips_a_render_with_no_release_flow(onboard_github: OnboardHarness) -> None:
    report = _run(onboard_github, only=frozenset({6}), release_flow=False)

    assert [(row.state, row.reason) for row in report.rows] == [
        (RowState.SKIPPED, "the baseline has no release flow")
    ]


def test_no_copier_program_makes_only_the_baseline_rows_not_readable(
    onboard_github: OnboardHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_which = shutil.which
    monkeypatch.setattr(
        shutil,
        "which",
        lambda name, *a, **k: None if name == "copier" else real_which(name, *a, **k),
    )

    report = _run(onboard_github)

    unreadable = {n for n, state in _states(report).items() if state is RowState.NOT_READABLE}
    assert unreadable == {6, 9, 11}, render_report(report)
    assert "copier is not on PATH" in str(_row(report, 6).reason)
    assert [step.document for step in report.agent_steps if "copier" in step.text] == [DOC_COPIER]
    assert any("devtools image" in step.text for step in report.agent_steps)
    assert not any("copier" in step.text for step in report.person_steps)


def test_a_token_without_workflow_stops_a_confirm_before_any_write(
    onboard_github: OnboardHarness,
) -> None:
    onboard_github.state.scopes = "repo"

    report = _run(onboard_github, confirm=True)

    assert _row(report, 0).state is RowState.FAILED
    assert "workflow" in str(_row(report, 0).reason)
    assert onboard_github.writes() == []


@pytest.mark.parametrize("confirm", [False, True], ids=["plan", "confirm"])
def test_a_missing_repository_fails_with_the_step_of_the_opentofu_root(
    onboard_github: OnboardHarness, confirm: bool
) -> None:
    """An OpenTofu root creates a repository (ADR 0041), so row 0 names the root and no row
    writes."""
    onboard_github.state.exists = False

    report = _run(onboard_github, confirm=confirm)

    preflight = _row(report, 0)
    assert preflight.state is RowState.FAILED, render_report(report)
    assert preflight.reason == "GitHub has no repository of this name"
    (step,) = preflight.agent_steps
    assert step.command == "devops tf converge <root>"
    assert all(
        name in step.text
        for name in (REPO, "`tf/github/example-org`", "`tf/github/example-org-private`")
    )
    assert {row.state for row in report.rows if row.number > 0} == {RowState.SKIPPED}
    assert report.failing is True
    assert onboard_github.writes() == []


def test_no_row_reads_or_writes_a_setting_of_the_opentofu_root(
    onboard_github: OnboardHarness,
) -> None:
    """The OpenTofu root holds the repository, its settings, the environment `release` and the
    ruleset `main` (ADR 0041). A confirmed run shows no row of them and sends no write to one."""
    state = onboard_github.state
    state.code_quality = {"state": "not-configured"}
    main = copy.deepcopy(state.rulesets[0])

    report = _run(onboard_github, confirm=True)

    assert {row.number for row in report.rows}.isdisjoint({1, 2, 5})
    environment = f"/repos/{REPO}/environments/release"
    assert onboard_github.writes()[:4] == [
        f"PUT /repos/{REPO}/private-vulnerability-reporting",
        f"PUT /repos/{REPO}/immutable-releases",
        f"PATCH /repos/{REPO}/code-scanning/default-setup",
        f"PATCH /repos/{REPO}/code-quality/setup",
    ]
    assert [write for write in onboard_github.writes() if environment in write] == [
        f"POST {environment}/variables"
    ]
    paths = {request.url.path for request in onboard_github.api.sent}
    assert paths.isdisjoint(
        {f"/repos/{REPO}/vulnerability-alerts", f"/repos/{REPO}/actions/permissions/workflow"}
    )
    assert state.rulesets[0] == main


def test_a_dirty_checkout_refuses_the_service_row(
    onboard_github: OnboardHarness,
) -> None:
    onboard_github.processes.answer(
        lambda call: call.argv[:2] == ("git", "status"),
        ProcessAnswer(stdout=" M config.yaml\n"),
    )

    report = _run(onboard_github, confirm=True)

    assert _row(report, 13).state is RowState.REFUSED
    assert _row(report, 13).reason == "the checkout has 1 changed files"
    assert load_settings().service.repos == []
    assert onboard_github.calls("deploy-stack") == []


def test_the_deploy_reads_the_tree_that_the_row_checked(
    onboard_github: OnboardHarness, infra_checkout: Path
) -> None:
    _run(onboard_github, confirm=True)

    deploys = [
        *onboard_github.calls("push-secrets"),
        *onboard_github.calls("deploy-stack"),
    ]
    assert [call.argv[-2:] for call in deploys] == [("--k8s-dir", str(infra_checkout))] * 2


def _in_infra(infra_checkout: Path, *prefix: str) -> Any:
    """A matcher of the git commands that run in the infra checkout."""
    return lambda call: call.cwd == infra_checkout.parent and call.argv[: len(prefix)] == prefix


def _in_workdir(harness: OnboardHarness, *prefix: str) -> Any:
    """A matcher of the git commands that run in the checkout of devops-cli."""
    return lambda call: call.cwd == harness.workdir and call.argv[: len(prefix)] == prefix


@pytest.mark.parametrize(
    ("command", "answer", "reason"),
    [
        (
            ("git", "status"),
            ProcessAnswer(stdout=" M k8s/a.yaml\n"),
            "has 1 changed files",
        ),
        (("git", "status"), ProcessAnswer(returncode=128), "git status failed"),
        (
            ("git", "fetch"),
            ProcessAnswer(returncode=128),
            "git fetch origin main failed",
        ),
        (
            ("git", "rev-parse", "HEAD"),
            ProcessAnswer(stdout="f" * 40),
            "HEAD is not origin/main",
        ),
    ],
    ids=["dirty", "broken", "unreachable", "stale"],
)
def test_a_dirty_or_stale_infra_checkout_refuses_the_service_row(
    onboard_github: OnboardHarness,
    infra_checkout: Path,
    command: tuple[str, ...],
    answer: ProcessAnswer,
    reason: str,
) -> None:
    onboard_github.processes.answer(_in_infra(infra_checkout, *command), answer)

    report = _run(onboard_github, confirm=True)

    row = _row(report, 13)
    assert (row.state, str(infra_checkout) in row.reason, reason in row.reason) == (
        RowState.REFUSED,
        True,
        True,
    ), row.reason
    assert load_settings().service.repos == []
    assert onboard_github.calls("push-secrets") == onboard_github.calls("deploy-stack") == []


@pytest.mark.parametrize(
    ("removed", "named"),
    [
        ("argocd/apps/agents.yaml", "argocd/apps"),
        ("cluster-secrets.toml", "cluster-secrets.toml"),
        ("../.git", "git checkout"),
        ("../.devops/project.toml", "infra.repos"),
    ],
    ids=["no-application", "no-secret-table", "no-checkout", "no-tree"],
)
def test_a_hollow_environment_tree_refuses_the_service_row(
    onboard_github: OnboardHarness, infra_checkout: Path, removed: str, named: str
) -> None:
    path = (infra_checkout / removed).resolve()
    shutil.rmtree(path) if path.is_dir() else path.unlink()

    report = _run(onboard_github, confirm=True)

    row = _row(report, 13)
    assert (row.state, named in row.reason) == (RowState.REFUSED, True), row.reason
    assert onboard_github.calls("push-secrets") == onboard_github.calls("deploy-stack") == []


def test_row_12_checks_app_hook_config_without_writing_repo_hooks_or_secret(
    onboard_github: OnboardHarness,
) -> None:
    """Row 12 reads GET /app/hook/config with the App JWT and never writes per-repo hooks or
    service.webhook_secrets (#4417)."""
    _store_hook_secret(onboard_github)

    report = _run(onboard_github, confirm=True, only=frozenset({12}))

    assert _states(report) == {12: P}
    assert any(req.url.path == "/app/hook/config" for req in onboard_github.api.sent)
    assert not any("/hooks" in req.url.path for req in onboard_github.api.sent)
    assert "service_webhook_secrets" not in onboard_github.keyring.values


def test_row_12_returns_person_when_app_hook_config_differs(
    onboard_github: OnboardHarness,
) -> None:
    """A mismatching App webhook URL or content type reports RowState.PERSON with step text."""
    onboard_github.state.app_hook_config = {
        "url": "https://other.example.com/hook",
        "content_type": "json",
    }

    report = _run(onboard_github, confirm=True, only=frozenset({12}))

    row = _row(report, 12)
    assert row.state is RowState.PERSON
    assert not any("/hooks" in req.url.path for req in onboard_github.api.sent)
    assert any("service.github_app.webhook_secret" in step.text for step in report.person_steps)


def test_row_12_is_not_readable_when_app_hook_config_fails(
    onboard_github: OnboardHarness,
) -> None:
    """An unreadable GET /app/hook/config makes row 12 NOT_READABLE with a setup step."""
    onboard_github.state.app_hook_config = None

    report = _run(onboard_github, only=frozenset({12}))

    row = _row(report, 12)
    assert row.state is RowState.NOT_READABLE
    assert row.steps


def test_row_12_reports_person_when_app_omits_required_webhook_event(
    onboard_github: OnboardHarness,
) -> None:
    """Row 12 reads GET /app and reports PERSON with a secret-free step naming missing events
    and the Permissions & events settings page, without sending writes (#7274)."""
    known_secret = "whsec-known-test-secret-7274"
    onboard_github.state.app_hook_config = {
        "url": WEBHOOK_URL,
        "content_type": "json",
        "secret": known_secret,
    }
    onboard_github.state.app_events = sorted(CONST_ROADMAP_WEBHOOK_EVENTS - {"issues"})

    report = _run(onboard_github, confirm=True, only=frozenset({12}))

    row = _row(report, 12)
    assert row.state is RowState.PERSON
    assert len(row.steps) == 1
    assert "issues" in row.steps[0].text
    assert "Permissions & events" in row.steps[0].text
    assert known_secret not in row.steps[0].text
    assert known_secret not in render_report(report)
    app_gets = [
        req for req in onboard_github.api.sent if req.method == "GET" and req.url.path == "/app"
    ]
    assert len(app_gets) == 1
    assert onboard_github.writes() == []
    assert not any(
        req.method in {"POST", "PATCH", "PUT", "DELETE"} for req in onboard_github.api.sent
    )


def test_row_12_is_present_when_app_subscribes_to_every_required_webhook_event(
    onboard_github: OnboardHarness,
) -> None:
    """An App whose events list holds every required event reports PRESENT with no step (#7274)."""
    _store_hook_secret(onboard_github)
    onboard_github.state.app_events = sorted((*CONST_ROADMAP_WEBHOOK_EVENTS, "ping"))

    report = _run(onboard_github, confirm=True, only=frozenset({12}))

    row = _row(report, 12)
    assert row.state is RowState.PRESENT
    assert row.steps == ()
    assert [
        req for req in onboard_github.api.sent if req.method == "GET" and req.url.path == "/app"
    ]


def test_row_12_is_not_readable_when_app_endpoint_fails(
    onboard_github: OnboardHarness,
) -> None:
    """An unreadable GET /app makes row 12 NOT_READABLE with a setup step (#7274)."""
    _store_hook_secret(onboard_github)
    onboard_github.state.app_events = None
    onboard_github.state.release_app = False

    report = _run(onboard_github, only=frozenset({12}))

    row = _row(report, 12)
    assert row.state is RowState.NOT_READABLE
    assert row.steps


def test_a_confirm_with_nothing_to_change_starts_no_git(
    onboard_github: OnboardHarness, config: Any
) -> None:
    _onboarded(onboard_github, config)
    onboard_github.processes.calls.clear()

    report = _run(onboard_github, confirm=True)

    assert (_row(report, 12).state, _row(report, 13).state) == (P, P)
    assert [call.argv for call in onboard_github.processes.calls if call.argv[:1] == ("git",)] == []


def test_a_differing_label_is_kept(onboard_github: OnboardHarness) -> None:
    onboard_github.state.labels = [{"name": "scope/ci", "color": "000000", "description": "ci"}]

    report = _run(onboard_github, confirm=True, only=frozenset({8}))

    assert "label scope/ci" in report.kept
    assert not any(write.startswith("PATCH") for write in onboard_github.writes())
    assert "create scope/docs" in _row(report, 8).changes


def test_checks_that_do_not_end_leave_the_template_row_waiting(
    onboard_github: OnboardHarness, clock: Any
) -> None:
    onboard_github.state.check_runs = [
        {"name": CHECK_NAME, "status": "in_progress", "conclusion": None}
    ]

    report = _run(onboard_github, confirm=True)

    assert _row(report, 9).state is RowState.WAITING
    assert _row(report, 11).state is RowState.SKIPPED
    assert "POST /graphql" not in onboard_github.writes()
    assert len(_check_calls(onboard_github)) >= 2


def test_a_pull_request_with_nothing_to_wait_for_merges(
    onboard_github: OnboardHarness,
) -> None:
    onboard_github.state.merge_state = "CLEAN"

    _run(onboard_github, confirm=True)

    assert onboard_github.state.graphql == ["markPullRequestReadyForReview"]
    merge_calls = onboard_github.calls("merge")
    assert len(merge_calls) == 1
    assert list(merge_calls[0].argv[:8]) == [
        "gh",
        "pr",
        "merge",
        "1",
        "--repo",
        REPO,
        "--auto",
        "--squash",
    ]
    assert "--match-head-commit" in merge_calls[0].argv
    assert onboard_github.state.refs["main"] == "merged"


def test_a_head_that_moves_after_its_checks_does_not_merge(
    onboard_github: OnboardHarness,
) -> None:
    onboard_github.state.merge_state = "CLEAN"
    onboard_github.state.push_during_checks = True

    report = _run(onboard_github, confirm=True)

    assert _row(report, 11).state is RowState.WAITING, render_report(report)
    assert "the next run" in str(_row(report, 11).reason)
    assert onboard_github.state.refs["main"] != "merged"
    assert onboard_github.state.pulls[0]["auto_merge"] is None


def test_an_unreadable_store_informs_only(onboard_github: OnboardHarness, config: Any) -> None:
    _onboarded(onboard_github, config)
    onboard_github.qdrant.fail_operation("count_points")

    report = _run(onboard_github)

    assert _row(report, 15).state is RowState.NOT_READABLE
    assert report.failing is False


def test_a_missing_release_key_is_the_last_person_step(
    onboard_github: OnboardHarness,
) -> None:
    del onboard_github.keyring.values["github_release_app_private_key"]

    report = _run(onboard_github)

    last = render_report(report).splitlines()[-1]
    assert "devops config set github.release_app_private_key" in last
    assert DOC_SECRETS in last


def test_a_service_repository_gets_the_agent_step_of_its_entry(
    onboard_github: OnboardHarness,
) -> None:
    report = _run(onboard_github, service=True, only=frozenset({14}))

    assert _states(report) == {14: RowState.PERSON}
    assert "k8s/services/app.yaml" in report.agent_steps[0].text
    assert not any("k8s/services/app.yaml" in step.text for step in report.person_steps)


def test_a_drifted_repository_gets_one_write_for_each_difference(
    onboard_github: OnboardHarness, config: Any
) -> None:
    _onboarded(onboard_github, config)
    state = onboard_github.state
    state.immutable_releases = False
    state.code_scanning["query_suite"] = "extended"
    state.code_quality = {"state": "not-configured"}

    report = _run(onboard_github, confirm=True, deploy=False)

    assert onboard_github.writes() == [
        "PUT /repos/example-org/app/immutable-releases",
        "PATCH /repos/example-org/app/code-scanning/default-setup",
        "PATCH /repos/example-org/app/code-quality/setup",
    ]
    assert _row(report, 3).changes == (
        "immutable_releases: true",
        "code_scanning_default_setup.query_suite: default",
    )
    assert (state.code_scanning["state"], state.code_quality["state"]) == ("configured",) * 2
    assert _row(report, 12).state is RowState.PRESENT
    assert _row(report, 13).state is RowState.PRESENT
    assert onboard_github.calls("deploy-stack") == []
    assert not any("deploy-stack" in step.text for step in report.person_steps)
    assert not any("deploy-stack" in step.text for step in report.agent_steps)


def test_a_stale_template_pull_request_gets_a_new_commit(
    onboard_github: OnboardHarness,
) -> None:
    _run(onboard_github, confirm=True, only=frozenset({9}))
    state = onboard_github.state
    first_head = state.refs[TEMPLATE_BRANCH]
    state.commits[first_head] = {
        path: text
        for path, text in state.commits[first_head].items()
        if path != ".github/labels.yml"
    }
    onboard_github.api.sent.clear()

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert _row(report, 9).changes == ("add .github/labels.yml",)
    assert f"PATCH /repos/{REPO}/git/refs/heads/{TEMPLATE_BRANCH}" in onboard_github.writes()
    assert f"POST /repos/{REPO}/pulls" not in onboard_github.writes()


def _move_main(harness: OnboardHarness, path: str = "CHANGELOG.md") -> str:
    """One new commit on the default branch that no template file touches, and its sha."""
    state = harness.state
    old = state.refs["main"]
    state.commits["cnext"] = {**state.commits[old], path: "# changes\n"}
    state.parents["cnext"] = [old]
    state.refs["main"] = "cnext"
    return "cnext"


def _pull_diff(harness: OnboardHarness) -> set[str]:
    """The files that the template branch changes since its merge base with the default branch."""
    session = get_github_session()
    base, head = harness.state.refs["main"], harness.state.refs[TEMPLATE_BRANCH]
    answer = session.rest("GET", f"/repos/{REPO}/compare/{base}...{head}")
    return {entry["filename"] for entry in answer["files"]}


def test_a_new_template_commit_has_the_default_head_as_parent(
    onboard_github: OnboardHarness,
) -> None:
    """The branch is the default head plus one commit, so the pull request holds the template
    change only (#8334)."""
    state = onboard_github.state
    _run(onboard_github, confirm=True, only=frozenset({9}))
    first_head = state.refs[TEMPLATE_BRANCH]
    state.commits[first_head] = {
        path: text
        for path, text in state.commits[first_head].items()
        if path != ".github/labels.yml"
    }
    main_head = _move_main(onboard_github)

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert _row(report, 9).changes == ("add .github/labels.yml",)
    new_head = state.refs[TEMPLATE_BRANCH]
    assert new_head != first_head
    assert state.parents[new_head] == [main_head]
    assert "CHANGELOG.md" not in _pull_diff(onboard_github)
    assert ".github/labels.yml" in _pull_diff(onboard_github)


def test_a_commit_on_the_default_branch_alone_sends_no_template_write(
    onboard_github: OnboardHarness,
) -> None:
    """A change of the default branch that no template file touches gives no new commit (#8334)."""
    state = onboard_github.state
    _run(onboard_github, confirm=True, only=frozenset({9}))
    first_head = state.refs[TEMPLATE_BRANCH]
    _move_main(onboard_github)
    onboard_github.api.sent.clear()

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert onboard_github.writes() == []
    assert state.refs[TEMPLATE_BRANCH] == first_head
    assert _row(report, 9).state is not RowState.FAILED, render_report(report)


def _template_writes(harness: OnboardHarness) -> list[str]:
    """Each write of the run to a Git object, a branch or a pull request, which rows 9 and 11 of
    the template pull request make."""
    return [write for write in harness.writes() if "/git/" in write or "/pulls" in write]


def _check_calls(harness: OnboardHarness) -> list[tuple[str, ...]]:
    """The argv of each `gh pr checks` child that the run starts, in order."""
    return [
        tuple(call.argv)
        for call in harness.processes.calls
        if call.argv[:3] == ("gh", "pr", "checks")
    ]


def test_a_sha256_open_template_pull_request_that_holds_the_render_sends_no_write(
    onboard_github: OnboardHarness,
) -> None:
    """A SHA-256 repository whose open template pull request holds the rendered files gets no new
    commit, and row 11 goes on with the passed checks (#10921)."""
    state = onboard_github.state
    state.object_format = "sha256"
    _run(onboard_github, confirm=True, only=frozenset({9}))
    head = state.refs[TEMPLATE_BRANCH]
    onboard_github.api.sent.clear()

    report = _run(onboard_github, confirm=True, only=frozenset({9, 11}))

    assert _template_writes(onboard_github) == [], render_report(report)
    assert state.refs[TEMPLATE_BRANCH] == head
    assert _row(report, 9).changes == (), render_report(report)
    assert "checks passed" in str(_row(report, 9).reason)
    assert _row(report, 11).state is RowState.APPLIED, render_report(report)
    assert state.graphql == ["markPullRequestReadyForReview"]
    assert len(onboard_github.calls("merge")) == 1


def test_a_sha256_default_branch_file_that_equals_the_render_is_no_kept_file(
    onboard_github: OnboardHarness, config: Any
) -> None:
    """A SHA-256 repository whose default branch holds the rendered files counts each as held
    (#10921)."""
    _onboarded(onboard_github, config)
    onboard_github.state.object_format = "sha256"
    onboard_github.api.sent.clear()

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert _row(report, 9).state is P, render_report(report)
    assert report.kept == ()
    assert onboard_github.writes() == []


def test_a_sha256_open_template_pull_request_that_lacks_one_file_gets_one_commit(
    onboard_github: OnboardHarness, config: Any
) -> None:
    """A SHA-256 repository whose open template pull request lacks one rendered file gets one
    commit with that file, and a second run sends no write (#10921)."""
    _onboarded(onboard_github, config)
    state = onboard_github.state
    state.object_format = "sha256"
    main = state.refs["main"]
    held = {
        path: text for path, text in state.commits[main].items() if path != ".github/labels.yml"
    }
    # A root commit that never held the file: no commit of the history removed it.
    state.commits["c_root"] = held
    state.refs["main"] = "c_root"
    state.commits["pr_head"] = dict(held)
    state.parents["pr_head"] = ["c_root"]
    state.refs[TEMPLATE_BRANCH] = "pr_head"
    state.pulls[:] = [_open_template_pull("pr_head")]
    onboard_github.api.sent.clear()

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert _row(report, 9).changes == ("add .github/labels.yml",), render_report(report)
    assert _tree_paths(onboard_github) == {".github/labels.yml"}
    head = state.refs[TEMPLATE_BRANCH]
    assert head != "pr_head"
    onboard_github.api.sent.clear()

    again = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert _row(again, 9).changes == (), render_report(again)
    assert _template_writes(onboard_github) == []
    assert state.refs[TEMPLATE_BRANCH] == head


@pytest.mark.parametrize("object_format", ["sha1", "sha256"])
def test_an_answer_source_change_sends_no_write(
    onboard_github: OnboardHarness, object_format: str
) -> None:
    """An answer whose source changes from `default` to `repository` renders the same file bytes,
    so the second run sends no write (#10921)."""
    onboard_github.state.object_format = object_format
    first = _run(onboard_github, confirm=True, only=frozenset({9}))
    head = onboard_github.state.refs[TEMPLATE_BRANCH]
    onboard_github.api.sent.clear()

    second = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert {item.name: item.source for item in first.answers}["scopes"] == "default"
    assert {item.name: item.source for item in second.answers}["scopes"] == "repository"
    assert _row(second, 9).changes == (), render_report(second)
    assert _template_writes(onboard_github) == [], render_report(second)
    assert onboard_github.state.refs[TEMPLATE_BRANCH] == head


def test_files_that_the_repository_owns_get_no_template_write(
    onboard_github: OnboardHarness, config: Any
) -> None:
    """A repository with its own AGENTS.md, CODEOWNERS and openspec/config.yaml keeps them: the
    round sends no write and opens no pull request (#8334)."""
    _onboarded(onboard_github, config)
    state = onboard_github.state
    main = state.refs["main"]
    own = {
        "AGENTS.md": "# rules of this repository\n",
        ".github/CODEOWNERS": "* @example-org/maintainers\n",
        "openspec/config.yaml": "context: |\n  Product: this repository.\n",
    }
    assert set(own) <= set(state.commits[main])
    state.commits[main] = {**state.commits[main], **own}
    onboard_github.api.sent.clear()

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert _row(report, 9).state is P, render_report(report)
    assert onboard_github.writes() == []
    assert state.pulls == []
    assert {f"file {path}" for path in own} <= set(report.kept)
    assert {path: state.commits[state.refs["main"]][path] for path in own} == own


def _remove_on_main(harness: OnboardHarness, *paths: str) -> None:
    """One merged commit on the default branch that deletes `paths`, after a commit that holds
    them."""
    state = harness.state
    old = state.refs["main"]
    state.commits["cheld"] = {**state.commits[old], **{path: "held\n" for path in paths}}
    state.parents["cheld"] = [old]
    state.commits["cgone"] = {
        path: text for path, text in state.commits["cheld"].items() if path not in paths
    }
    state.parents["cgone"] = ["cheld"]
    state.refs["main"] = "cgone"


def test_a_file_that_a_merged_commit_removed_is_not_added_again(
    onboard_github: OnboardHarness,
) -> None:
    """A repository without `.copier-answers.yml` or `.github/labels.yml` because a merged commit
    removed it gets no write of that file, and the report names the removal (#9161)."""
    _remove_on_main(onboard_github, ".copier-answers.yml", ".github/labels.yml")

    report = _run(onboard_github, confirm=True, only=frozenset({9}), release_type="simple")

    assert _row(report, 9).state is RowState.APPLIED, render_report(report)
    paths = _tree_paths(onboard_github)
    assert ".copier-answers.yml" not in paths
    assert ".github/labels.yml" not in paths
    assert ".github/CODEOWNERS" in paths
    assert any(
        item.startswith("file .copier-answers.yml") and "removed" in item for item in report.kept
    ), report.kept


def test_an_open_template_pull_request_drops_a_file_that_a_merged_commit_removed(
    onboard_github: OnboardHarness,
) -> None:
    """An older run left `.github/labels.yml` in the open pull request. A merged commit removed
    the file from the default branch since then, so the next commit of the branch drops it
    (#9161)."""
    _run(onboard_github, confirm=True, only=frozenset({9}), release_type="simple")
    state = onboard_github.state
    assert ".github/labels.yml" in state.commits[state.refs[TEMPLATE_BRANCH]]
    _remove_on_main(onboard_github, ".github/labels.yml")

    report = _run(onboard_github, confirm=True, only=frozenset({9}), release_type="simple")

    assert "remove .github/labels.yml" in _row(report, 9).changes, render_report(report)
    assert ".github/labels.yml" not in state.commits[state.refs[TEMPLATE_BRANCH]]


def test_a_repository_that_removed_each_template_file_gets_no_pull_request(
    onboard_github: OnboardHarness,
) -> None:
    """When a merged commit removed each file that the repository lacks, the run opens no pull
    request and sends no write (#9161)."""
    _run(onboard_github, confirm=True, only=frozenset({9}), release_type="simple")
    state = onboard_github.state
    state.merge_template_pull()
    state.pulls.clear()
    removed = ("CHANGELOG.md", ".github/CODEOWNERS", "version.txt")
    _remove_on_main(onboard_github, *removed)
    state.refs.pop(TEMPLATE_BRANCH, None)
    onboard_github.api.sent.clear()

    report = _run(onboard_github, confirm=True, only=frozenset({9}), release_type="simple")

    assert onboard_github.writes() == [], render_report(report)
    assert state.pulls == []
    assert _row(report, 9).state is P, render_report(report)


def test_a_folder_at_a_template_path_is_held_whatever_the_path(
    onboard_github: OnboardHarness,
) -> None:
    """A path that GitHub holds as a folder or link counts as held for each template file, not
    only for the files of `_skip_if_exists`: a write would replace it with a regular file."""
    state = onboard_github.state
    state.commits["c0"] = {**state.commits["c0"], ".github/CODEOWNERS/own": "* @example-org\n"}

    report = _run(onboard_github, confirm=True, only=frozenset({9}), release_type="simple")

    assert _row(report, 9).state is RowState.APPLIED, render_report(report)
    assert ".github/CODEOWNERS" not in _tree_paths(onboard_github)
    assert ".github/labels.yml" in _tree_paths(onboard_github)


def test_the_files_that_the_repository_lacks_are_read_at_the_default_head(
    onboard_github: OnboardHarness,
) -> None:
    """The comparison of the files and the base of the tree use one commit: a file that main gains
    between the two must not be written over."""
    state = onboard_github.state
    head = state.refs["main"]

    _run(onboard_github, confirm=True, only=frozenset({9}), release_type="simple")

    prefix = f"/repos/{REPO}/git/trees/"
    compared = [
        request.url.path.removeprefix(prefix)
        for request in onboard_github.api.sent
        if request.method == "GET" and request.url.path.startswith(prefix)
    ]
    assert compared == [head]


def test_a_bot_template_pull_request_requests_the_repository_owner(
    onboard_github: OnboardHarness,
) -> None:
    onboard_github.state.pull_author = "devops-cli-service[bot]"

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert _row(report, 9).state is RowState.APPLIED, render_report(report)
    assert f"POST /repos/{REPO}/pulls/1/requested_reviewers" in onboard_github.writes()
    assert [entry["login"] for entry in onboard_github.state.pulls[0]["requested_reviewers"]] == [
        "example-org"
    ]


def test_an_owner_template_pull_request_skips_requesting_the_owner(
    onboard_github: OnboardHarness,
) -> None:
    onboard_github.state.pull_author = "example-org"

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert _row(report, 9).state is RowState.APPLIED, render_report(report)
    assert f"POST /repos/{REPO}/pulls/1/requested_reviewers" not in onboard_github.writes()


def test_a_confirmed_run_starts_the_pass_of_an_index_that_is_not_current(
    onboard_github: OnboardHarness, config: Any
) -> None:
    _onboarded(onboard_github, config)
    onboard_github.qdrant.collections.clear()
    onboard_github.processes.answer(
        lambda call: "ls-remote" in call.argv,
        ProcessAnswer(returncode=1, stderr="no remote"),
    )

    report = _run(onboard_github, confirm=True, only=frozenset({15}))

    started = onboard_github.calls("ls-remote")
    assert [call.argv[-2] for call in started] == [f"https://github.com/{REPO}.git"]
    assert (_row(report, 15).state, report.failing) == (RowState.FAILED, False)


def _hold_points(harness: OnboardHarness, category: str, *paths: str) -> None:
    """Hold one point of `category` in the one RAG collection for each of `paths`, for REPO."""
    for path in paths:
        seed_chunk(
            harness.qdrant,
            FakeEmbedder(),
            f"text of {path}\n",
            collection=rag_collection_name(),
            file_path=path,
            category=category,
            project_name=REPO,
            visibility="public",
        )


def test_the_index_line_counts_the_code_and_the_docs_points_apart(
    onboard_github: OnboardHarness, config: Any
) -> None:
    """The collection holds two code points and one docs point of REPO, and a docs point of
    another repository. Each count reads its own category and its own repository (#9636)."""
    _onboarded(onboard_github, config)
    _hold_points(onboard_github, "code", "src/extra.py")
    seed_chunk(
        onboard_github.qdrant,
        FakeEmbedder(),
        "text of other\n",
        collection=rag_collection_name(),
        file_path="docs/other.md",
        category="docs",
        project_name="owner/other",
    )

    report = _run(onboard_github, only=frozenset({15}))

    assert _row(report, 15).changes[0] == "indexed: present (code 2, docs 1)", render_report(report)


def test_an_index_with_code_points_and_no_docs_points_is_partial(
    onboard_github: OnboardHarness, config: Any
) -> None:
    """A repository whose docs are not indexed is not current, whatever its code count is."""
    _onboarded(onboard_github, config)
    onboard_github.qdrant.collections[rag_collection_name()] = [
        point
        for point in onboard_github.qdrant.collections[rag_collection_name()]
        if point["payload"]["category"] == "code"
    ]

    report = _run(onboard_github, only=frozenset({15}))

    assert _row(report, 15).changes[0] == "indexed: partial (code 1, docs 0)", render_report(report)


def _writes_of_row_10(harness: OnboardHarness) -> list[dict[str, Any]]:
    """The body of each write to a ruleset of REPO."""
    return [
        json.loads(request.content)
        for request in harness.api.sent
        if request.method != "GET" and "/rulesets" in request.url.path
    ]


def _quality_ruleset(**changes: Any) -> dict[str, Any]:
    return {**copy.deepcopy(QUALITY_RULESET), **changes}


def test_row_10_creates_the_quality_ruleset_once(onboard_github: OnboardHarness) -> None:
    """A repository with no ruleset `quality` gets one, with the one rule that the provider cannot
    hold, and a second run sends no write (integrations/terraform-provider-github#3664)."""
    onboard_github.state.code_quality = {"state": "configured"}

    planned = _run(onboard_github, only=frozenset({10}))
    assert _states(planned) == {10: RowState.PENDING}, render_report(planned)
    assert _writes_of_row_10(onboard_github) == []

    first = _run(onboard_github, confirm=True, only=frozenset({10}))
    second = _run(onboard_github, confirm=True, only=frozenset({10}))

    assert _states(first) == {10: RowState.APPLIED}, render_report(first)
    assert _row(first, 10).changes == ("ruleset quality: created with code_quality",)
    assert _states(second) == {10: P}, render_report(second)
    assert _writes_of_row_10(onboard_github) == [
        {
            "name": "quality",
            "target": "branch",
            "enforcement": "active",
            "bypass_actors": [],
            "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
            "rules": [{"type": "code_quality", "parameters": {"severity": "errors"}}],
        }
    ]


def test_row_10_keeps_a_quality_ruleset_of_other_parameters(
    onboard_github: OnboardHarness,
) -> None:
    """The owner can change a threshold on GitHub: the row never writes `quality` again."""
    onboard_github.state.code_quality = {"state": "configured"}
    onboard_github.state.rulesets.append(
        _quality_ruleset(
            enforcement="evaluate",
            rules=[
                {"type": "code_quality", "parameters": {"severity": "warnings"}},
                {"type": "code_coverage", "parameters": {}},
            ],
        )
    )

    report = _run(onboard_github, confirm=True, only=frozenset({10}))

    assert _states(report) == {10: P}, render_report(report)
    assert onboard_github.writes() == []


@pytest.mark.parametrize("kind", ["code_quality", "code_coverage"])
def test_row_10_leaves_a_rule_that_main_still_holds_to_converge(
    onboard_github: OnboardHarness, kind: str
) -> None:
    """`devops tf converge` moves the rule from `main` to `quality`. A ruleset `quality` with other
    parameters would stop that move, so the row creates none."""
    onboard_github.state.code_quality = {"state": "configured"}
    onboard_github.state.rulesets[0]["rules"].append({"type": kind, "parameters": {}})

    report = _run(onboard_github, confirm=True, only=frozenset({10}))

    row = _row(report, 10)
    assert row.state is RowState.PERSON, render_report(report)
    assert row.reason == f"the ruleset main still holds {kind}"
    assert [step.command for step in row.agent_steps] == ["devops tf converge <root>"]
    assert onboard_github.writes() == []


def test_row_10_is_not_available_when_the_plan_has_no_code_quality(
    onboard_github: OnboardHarness,
) -> None:
    """GitHub refuses the rule `code_quality` to an account whose plan has no Code Quality, so the
    row plans no ruleset, and the row is no drift (#10423)."""
    onboard_github.state.code_quality = None

    report = _run(onboard_github, confirm=True, only=frozenset({10}))

    assert _states(report) == {10: RowState.NOT_AVAILABLE}, render_report(report)
    assert "Code Quality" in str(_row(report, 10).reason)
    assert onboard_github.writes() == []
    assert drift_counts(report).drift == 0


@pytest.mark.parametrize(
    ("path", "row"),
    [("rulesets", 10), ("immutable-releases", 3), ("code-scanning/default-setup", 3)],
)
def test_a_rate_limit_is_no_limit_of_the_plan(
    onboard_github: OnboardHarness, path: str, row: int
) -> None:
    """GitHub answers a rate limit with a 403, as it answers a setting that the plan of a private
    repository lacks. Only the second one is `skipped` or `not available`."""
    state = onboard_github.state
    state.private = True
    state.payload.update(private=True, visibility="private")
    state.private_reporting = state.immutable_releases = True
    state.rate_limited_path = path

    report = _run(onboard_github, confirm=True, only=frozenset({row}))

    assert _states(report) == {row: RowState.NOT_READABLE}, render_report(report)
    assert onboard_github.writes() == []


def test_a_failed_read_of_the_rulesets_creates_no_quality_ruleset(
    onboard_github: OnboardHarness,
) -> None:
    """A public repository has rulesets on each plan, so a 403 there says that the read failed. The
    row cannot say that `quality` is absent, so it writes nothing."""
    onboard_github.state.rulesets_forbidden = True
    onboard_github.state.code_quality = {"state": "configured"}

    report = _run(onboard_github, confirm=True, only=frozenset({10}))

    assert _states(report) == {10: RowState.NOT_READABLE}, render_report(report)
    assert onboard_github.writes() == []


def _open_template_pr_at_baseline(harness: OnboardHarness) -> None:
    """Seed `main` with all new-baseline files and open a template PR on `TEMPLATE_BRANCH`."""
    _run(harness, confirm=True, only=frozenset({9}))
    state = harness.state
    branch_head = state.refs[TEMPLATE_BRANCH]
    main_head = state.refs["main"]
    state.commits[main_head] = dict(state.commits[branch_head])


def test_template_row_removes_dropped_baseline_file(
    onboard_github: OnboardHarness,
) -> None:
    """Row 9 drops a stale template-only file absent from both default branch and new baseline (#7310)."""
    _open_template_pr_at_baseline(onboard_github)
    state = onboard_github.state
    branch_head = state.refs[TEMPLATE_BRANCH]
    state.commits[branch_head] = {
        **state.commits[branch_head],
        "version.txt": "0.0.0\n",
    }

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert "remove version.txt" in _row(report, 9).changes
    assert "version.txt" not in state.commits[state.refs[TEMPLATE_BRANCH]]


def test_template_row_plans_removal_without_write(
    onboard_github: OnboardHarness,
) -> None:
    """A plan lists `remove <path>` for a dropped baseline file and sends no tree write (#7310)."""
    _open_template_pr_at_baseline(onboard_github)
    state = onboard_github.state
    branch_head = state.refs[TEMPLATE_BRANCH]
    state.commits[branch_head] = {
        **state.commits[branch_head],
        "version.txt": "0.0.0\n",
    }
    onboard_github.api.sent.clear()

    report = _run(onboard_github, confirm=False, only=frozenset({9}))

    assert "remove version.txt" in _row(report, 9).changes
    assert f"POST /repos/{REPO}/git/trees" not in onboard_github.writes()


def test_template_row_keeps_default_branch_file(onboard_github: OnboardHarness) -> None:
    """Row 9 keeps a file held by the default branch even when the baseline does not hold it (#7310)."""
    _open_template_pr_at_baseline(onboard_github)
    state = onboard_github.state
    main_head = state.refs["main"]
    branch_head = state.refs[TEMPLATE_BRANCH]
    state.commits[main_head] = {**state.commits[main_head], "README.md": "# Repo\n"}
    state.commits[branch_head] = {
        **state.commits[branch_head],
        "README.md": "# Repo\n",
        "version.txt": "0.0.0\n",
    }

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert "remove README.md" not in _row(report, 9).changes
    assert state.commits[state.refs[TEMPLATE_BRANCH]]["README.md"] == "# Repo\n"
    assert "version.txt" not in state.commits[state.refs[TEMPLATE_BRANCH]]


def test_template_row_restores_default_branch_text(
    onboard_github: OnboardHarness,
) -> None:
    """When the template branch copy of a default-branch file differs outside baseline, row 9 restores default text (#7310)."""
    _open_template_pr_at_baseline(onboard_github)
    state = onboard_github.state
    main_head = state.refs["main"]
    branch_head = state.refs[TEMPLATE_BRANCH]
    state.commits[main_head] = {
        **state.commits[main_head],
        "README.md": "default text\n",
    }
    state.commits[branch_head] = {
        **state.commits[branch_head],
        "README.md": "stale text\n",
    }

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert _row(report, 9).state is RowState.APPLIED
    assert state.commits[state.refs[TEMPLATE_BRANCH]]["README.md"] == "default text\n"


def test_private_key_step_states_one_command_serves_later_repositories(
    onboard_github: OnboardHarness,
) -> None:
    """The private key step tells the user one command serves each later repository (#7305)."""
    del onboard_github.keyring.values["github_release_app_private_key"]
    _release_environment(onboard_github)

    report = _run(onboard_github, only=frozenset({6}))
    text = render_report(report)

    assert "devops config set github.release_app_private_key --from-file <file>" in text
    assert "each later repository" in text


@pytest.mark.parametrize(
    ("older", "newer", "expected_state", "row_eleven_runs"),
    [
        ("cancelled", "success", RowState.APPLIED, True),
        ("success", "failure", RowState.FAILED, False),
    ],
    ids=["newer-success-replaces-cancelled", "newer-failure-replaces-success"],
)
def test_row_9_evaluates_latest_check_run_per_check(
    onboard_github: OnboardHarness,
    older: str,
    newer: str,
    expected_state: RowState,
    row_eleven_runs: bool,
) -> None:
    """Row 9 evaluates only the latest run of each check on the head SHA (#7794)."""
    onboard_github.state.merge_state = "CLEAN"
    onboard_github.state.check_runs = [
        {
            "name": CHECK_NAME,
            "status": "completed",
            "conclusion": older,
            "started_at": "2026-11-29T17:11:39Z",
            "app": {"id": _ACTIONS},
        },
        {
            "name": CHECK_NAME,
            "status": "completed",
            "conclusion": newer,
            "started_at": "2026-11-29T17:11:41Z",
            "app": {"id": _ACTIONS},
        },
    ]

    report = _run(onboard_github, confirm=True)

    assert _row(report, 9).state is expected_state, render_report(report)
    if row_eleven_runs:
        assert _row(report, 11).state is RowState.APPLIED
    else:
        assert CHECK_NAME in (_row(report, 9).reason or "")
        assert _row(report, 11).state is RowState.SKIPPED


def test_row_9_polls_the_checks_without_watch_or_required_flag(
    onboard_github: OnboardHarness, clock: Any
) -> None:
    """Row 9 reads `gh pr checks --json` again while a check is pending, with no watch child and
    no `--required` flag (#7512)."""
    from devops_cli.github.check_verdict import pr_checks_args

    state = onboard_github.state
    state.check_runs = [{"name": CHECK_NAME, "status": "in_progress", "conclusion": None}]
    clock.after_each_sleep(
        lambda: setattr(
            state,
            "check_runs",
            [{"name": CHECK_NAME, "status": "completed", "conclusion": "success"}],
        )
    )

    _run(onboard_github, confirm=True)

    check_calls = _check_calls(onboard_github)
    assert len(check_calls) >= 2
    # Each read is the one `gh pr checks` call of `read_pr_checks`: a JSON read of the checks of
    # the head, with no watch child and no required-only flag.
    assert set(check_calls) == {tuple(pr_checks_args(1, REPO))}


def test_row_9_polls_the_checks_of_the_current_head_until_they_pass(
    onboard_github: OnboardHarness, clock: Any
) -> None:
    """Row 9 waits for the checks of the head that the pull request holds, and lets row 11 go on
    (#10921)."""
    state = onboard_github.state
    state.check_runs = [{"name": CHECK_NAME, "status": "in_progress", "conclusion": None}]
    clock.after_each_sleep(
        lambda: setattr(
            state,
            "check_runs",
            [{"name": CHECK_NAME, "status": "completed", "conclusion": "success"}],
        )
    )

    report = _run(onboard_github, confirm=True)

    assert _row(report, 9).state is RowState.APPLIED, render_report(report)
    assert _row(report, 11).state is not RowState.SKIPPED, render_report(report)
    assert state.graphql == ["markPullRequestReadyForReview"]


def test_row_9_fails_on_non_required_check_bucket_fail(
    onboard_github: OnboardHarness,
) -> None:
    """A failed non-required check bucket fails row 9 naming the check and skips `gh pr merge` (#7512)."""
    onboard_github.state.check_runs = [
        {"name": "Trivy", "status": "completed", "conclusion": "failure"}
    ]

    report = _run(onboard_github, confirm=True)

    assert _row(report, 9).state is RowState.FAILED
    assert "Trivy" in str(_row(report, 9).reason)
    assert onboard_github.calls("merge") == []


def test_row_9_waits_on_no_checks_for_the_whole_wait(
    onboard_github: OnboardHarness, clock: Any
) -> None:
    """A head that reports no check keeps row 9 waiting for the 15 minutes of the wait, with no
    `gh pr merge` (#7512)."""
    onboard_github.state.check_runs = []

    report = _run(onboard_github, confirm=True)

    assert _row(report, 9).state is RowState.WAITING
    assert onboard_github.calls("merge") == []
    assert clock.monotonic() >= 900


def test_plan_records_pull_merge_without_running_gh_pr_merge(
    onboard_github: OnboardHarness,
) -> None:
    """`--plan` records `RUN gh pr merge <n>` in writes without starting `gh pr merge` (#7512)."""
    from devops_cli.config.settings import load_settings
    from devops_cli.github.onboard.model import OnboardOptions
    from devops_cli.github.onboard.routes import RouteWriter
    from devops_cli.github.onboard.run import onboard_repository
    from devops_cli.github.repo_ref import RepoRef
    from devops_cli.github.session import get_github_session

    _run(onboard_github, confirm=True, only=frozenset({9}))
    onboard_github.processes.calls.clear()
    recorded: list[str] = []
    orig_run = RouteWriter.run

    def capture_run(self: RouteWriter, key: str, action: Any, *, target: str | None = None) -> Any:
        out = orig_run(self, key, action, target=target)
        recorded.extend(self.recorded)
        return out

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(RouteWriter, "run", capture_run)
        options = OnboardOptions(repo=RepoRef(REPO), confirm=False, workdir=onboard_github.workdir)
        onboard_repository(options, session=get_github_session(), settings=load_settings())

    assert "RUN gh pr merge 1" in recorded
    assert onboard_github.calls("merge") == []


def test_legacy_check_poll_and_graphql_merge_symbols_removed() -> None:
    """`template_pr` drops `_read_checks`, `_wait_for_checks`, and GraphQL merge mutations (#7512)."""
    from pathlib import Path

    from devops_cli.github.onboard import template_pr

    for symbol in (
        "_read_checks",
        "_wait_for_checks",
        "_AUTO_MERGE_MUTATION",
        "_MERGE_MUTATION",
        "_MERGE_STATE_QUERY",
        "_MERGEABLE_NOW",
    ):
        assert not hasattr(template_pr, symbol)

    source = Path(template_pr.__file__).read_text(encoding="utf-8")
    assert "enablePullRequestAutoMerge" not in source
    assert "mergePullRequest" not in source


@pytest.mark.parametrize(
    ("attribute", "key", "status"),
    [
        ("private_reporting", "private_vulnerability_reporting", 404),
        ("immutable_releases", "immutable_releases", 403),
    ],
    ids=["pvr-404", "immutable-releases-403"],
)
def test_unavailable_security_toggle_is_not_available_not_drift(
    onboard_github: OnboardHarness,
    config: Any,
    attribute: str,
    key: str,
    status: int,
) -> None:
    """A toggle that GitHub answers with 403 or 404 is not available, not drift (#7789)."""
    _onboarded(onboard_github, config)
    setattr(onboard_github.state, attribute, status)

    planned = _run(onboard_github, only=frozenset({3}))
    row = _row(planned, 3)

    assert (row.state, row.changes, row.reason) == (
        P,
        (),
        f"not available on this plan: {key}",
    ), render_report(planned)
    assert planned.failing is False
    assert drift_counts(planned).drift == 0

    confirmed = _run(onboard_github, confirm=True, only=frozenset({3}))
    assert _row(confirmed, 3).state is P
    assert onboard_github.writes() == []


def test_row_3_code_scanning_unavailable_keeps_immutable_releases_pending(
    onboard_github: OnboardHarness,
    config: Any,
) -> None:
    """A private repository without GitHub Advanced Security names its unavailable settings and
    keeps `immutable_releases` as a pending difference that a person can fix (#10827)."""
    _onboarded(onboard_github, config)
    onboard_github.state.private_reporting = 404
    onboard_github.state.code_scanning_status = 404
    onboard_github.state.immutable_releases = False
    reason = (
        "not available on this plan: private_vulnerability_reporting, code_scanning_default_setup"
    )

    planned = _run(onboard_github, only=frozenset({3}))
    row = _row(planned, 3)

    assert (row.state, row.changes, row.reason) == (
        RowState.PENDING,
        ("immutable_releases: true",),
        reason,
    ), render_report(planned)

    onboard_github.state.immutable_releases = True
    planned = _run(onboard_github, only=frozenset({3}))
    row = _row(planned, 3)

    assert (row.state, row.changes, row.reason) == (P, (), reason), render_report(planned)
    assert drift_counts(planned).drift == 0

    confirmed = _run(onboard_github, confirm=True, only=frozenset({3}))
    assert _row(confirmed, 3).state is P, render_report(confirmed)
    assert onboard_github.writes() == []


def test_drift_count_not_available_row_is_no_drift() -> None:
    """The drift count includes the pending rows and leaves out a row that the plan cannot
    provide (#10827)."""
    pending = Row(3, "Security", RowState.PENDING, changes=("immutable_releases: true",))
    unavailable = Row(4, "Code Quality", RowState.NOT_AVAILABLE, reason="not available")
    report = OnboardReport(repo=REPO, template_ref=TEMPLATE_TAG, rows=(pending, unavailable))

    counts = drift_counts(report)

    assert (counts.drift, counts.not_readable, counts.state) == (1, 0, DriftState.DRIFT)
    only = OnboardReport(repo=REPO, template_ref=TEMPLATE_TAG, rows=(unavailable,))
    assert drift_counts(only).drift == 0


def test_security_toggle_server_error_makes_row_3_not_readable(
    onboard_github: OnboardHarness,
    config: Any,
) -> None:
    """A non-403/404 error on a toggle GET is not treated as unavailable or disabled (#7789)."""
    _onboarded(onboard_github, config)
    onboard_github.state.private_reporting = 500

    report = _run(onboard_github, only=frozenset({3}))

    assert _row(report, 3).state is RowState.NOT_READABLE


def test_template_row_keeps_a_differing_file_and_writes_a_missing_one(
    onboard_github: OnboardHarness,
) -> None:
    """A file that the repository holds with other text keeps it, and a missing file is written (#8334)."""
    state = onboard_github.state
    own = "# own header\n- name: type/bug\n"
    state.commits["c0"] = {**state.commits["c0"], ".github/labels.yml": own}

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert "file .github/labels.yml" in report.kept
    branch = state.commits[state.refs[TEMPLATE_BRANCH]]
    assert branch[".github/labels.yml"] == own
    assert ".copier-answers.yml" in _pull_diff(onboard_github)
    assert ".github/labels.yml" not in _pull_diff(onboard_github)


def test_a_kept_file_alone_opens_no_template_pull_request(
    onboard_github: OnboardHarness, config: Any
) -> None:
    """A repository that holds every template file, one with other text, gets no pull request (#8334)."""
    _onboarded(onboard_github, config)
    state = onboard_github.state
    main_head = state.refs["main"]
    original = state.commits[main_head][".github/labels.yml"]
    state.commits[main_head] = {
        **state.commits[main_head],
        ".github/labels.yml": "# custom header\n" + original,
    }
    onboard_github.api.sent.clear()

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert _row(report, 9).state is P, render_report(report)
    assert onboard_github.writes() == []
    assert state.pulls == []
    assert "file .github/labels.yml" in report.kept


def test_template_row_without_default_branch_commit_is_not_readable(
    onboard_github: OnboardHarness,
) -> None:
    """`template_row` returns NOT_READABLE when the default branch has no commit (#7411)."""
    onboard_github.state.refs.pop("main", None)

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    row = next(item for item in report.rows if item.number == 9)
    assert row.state == RowState.NOT_READABLE
    assert "has no commit on main" in (row.reason or "")


def test_template_row_dry_run_with_existing_pull_is_pending(
    onboard_github: OnboardHarness,
) -> None:
    """Dry-run `template_row` with an existing open PR and pending diffs returns PENDING (#7411)."""
    _run(onboard_github, confirm=True, only=frozenset({9}))
    state = onboard_github.state
    state.commits[state.refs[TEMPLATE_BRANCH]] = {
        **state.commits[state.refs[TEMPLATE_BRANCH]],
        ".github/labels.yml": "# stale content\n",
    }

    report = _run(onboard_github, confirm=False, only=frozenset({9}))

    row = next(item for item in report.rows if item.number == 9)
    assert row.state == RowState.PENDING
    assert row.changes


def _open_template_pull(head: str) -> dict[str, Any]:
    """The open draft template pull request of the fake GitHub, with `head` as its head."""
    return {
        "number": 1,
        "node_id": "PR_1",
        "state": "open",
        "draft": True,
        "merged": False,
        "auto_merge": None,
        "head": {"ref": TEMPLATE_BRANCH, "sha": head},
    }


# Files of `_skip_if_exists` of the template, with the text that the repository holds.
_OWNED_FILES = {".pre-commit-config.yaml": "repos: [own]\n", "version.txt": "0.2.0\n"}


def _tree_paths(harness: OnboardHarness) -> set[str]:
    """Each path that a tree write of the run holds."""
    return {
        entry["path"]
        for request in harness.api.sent
        if request.method == "POST" and request.url.path.endswith("/git/trees")
        for entry in json.loads(request.content)["tree"]
    }


def test_a_confirm_writes_no_file_that_the_repository_owns(
    onboard_github: OnboardHarness,
) -> None:
    """A held file of `_skip_if_exists` reaches no tree, and the merge keeps its text (#7873)."""
    state = onboard_github.state
    state.merge_state = "CLEAN"
    state.commits["c0"] = {**state.commits["c0"], **_OWNED_FILES}

    report = _run(onboard_github, confirm=True, release_type="simple")

    assert _row(report, 11).state is RowState.APPLIED, render_report(report)
    written = _tree_paths(onboard_github)
    assert ".github/labels.yml" in written
    assert written.isdisjoint(_OWNED_FILES)
    main = state.commits[state.refs["main"]]
    assert {path: main[path] for path in _OWNED_FILES} == _OWNED_FILES
    assert {f"file {path}" for path in _OWNED_FILES} <= set(report.kept)


def test_a_confirm_adds_an_owned_file_that_the_repository_lacks(
    onboard_github: OnboardHarness,
) -> None:
    """Copier writes a file of `_skip_if_exists` when the folder lacks it, and so does row 9."""
    state = onboard_github.state

    report = _run(onboard_github, confirm=True, only=frozenset({9}), release_type="simple")

    assert "add version.txt" in _row(report, 9).changes
    assert state.commits[state.refs[TEMPLATE_BRANCH]]["version.txt"] == "0.0.0\n"
    assert not report.kept


def test_owned_files_alone_open_no_template_pull_request(
    onboard_github: OnboardHarness, config: Any
) -> None:
    """A repository that differs from the render only in files that it owns has no drift."""
    _onboarded(onboard_github, config)
    state = onboard_github.state
    state.pulls.clear()
    main = state.refs["main"]
    state.commits[main] = {**state.commits[main], ".github/renovate.json": "{}\n"}
    onboard_github.api.sent.clear()

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert _row(report, 9).state is P, render_report(report)
    assert report.kept == ("file .github/renovate.json",)
    assert onboard_github.writes() == []


def test_row_9_restores_an_owned_file_on_the_template_pull_request(
    onboard_github: OnboardHarness,
) -> None:
    """An open template pull request that changes a held owned file gets the default text back."""
    _run(onboard_github, confirm=True, only=frozenset({9}), release_type="simple")
    state = onboard_github.state
    main = state.refs["main"]
    state.commits[main] = {**state.commits[main], "version.txt": "0.2.0\n"}

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert _row(report, 9).changes == ("restore version.txt",), render_report(report)
    assert state.commits[state.refs[TEMPLATE_BRANCH]]["version.txt"] == "0.2.0\n"


@pytest.mark.parametrize("on_branch", ["repos: []\n", None], ids=["changed", "deleted"])
def test_an_owned_file_that_alone_differs_on_the_branch_is_restored_and_not_merged(
    onboard_github: OnboardHarness, config: Any, on_branch: str | None
) -> None:
    """The branch gets the default file back with a commit of the default tree and no tree write.
    The pull request then adds no file to the default branch, so row 11 does not merge it."""
    _onboarded(onboard_github, config)
    state = onboard_github.state
    state.merge_state = "CLEAN"
    owned = ".pre-commit-config.yaml"
    main = state.refs["main"]
    state.commits[main] = {**state.commits[main], owned: "repos: [own]\n"}
    branch = {path: text for path, text in state.commits[main].items() if path != owned}
    if on_branch is not None:
        branch[owned] = on_branch
    state.commits["old"] = branch
    state.refs[TEMPLATE_BRANCH] = "old"
    state.pulls[:] = [_open_template_pull("old")]
    onboard_github.api.sent.clear()

    planned = _run(onboard_github, only=frozenset({9, 11}))
    report = _run(onboard_github, confirm=True, only=frozenset({9, 11}))
    again = _run(onboard_github, confirm=True, only=frozenset({9, 11}))

    assert _row(report, 9).changes == (f"restore {owned}", "close #1"), render_report(report)
    assert "1" in str(_row(report, 9).reason)
    assert "closed" in str(_row(report, 9).reason).lower()
    assert state.commits[state.refs[TEMPLATE_BRANCH]] == state.commits[main]
    assert state.pulls[0]["state"] == "closed"
    assert _tree_paths(onboard_github) == set()
    assert _states(planned) == {9: RowState.PENDING, 11: RowState.SKIPPED}
    assert _states(report) == {9: RowState.APPLIED, 11: RowState.SKIPPED}, render_report(report)
    assert "adds no file" in str(_row(report, 11).reason)
    assert onboard_github.calls("merge") == []
    assert _states(again) == {9: P, 11: P}, render_report(again)


def test_empty_open_template_pull_request_is_closed_and_second_run_finds_none(
    onboard_github: OnboardHarness, config: Any
) -> None:
    """An already-empty open template pull request is closed by row 9 and reported as closed."""
    _onboarded(onboard_github, config)
    state = onboard_github.state
    main = state.refs["main"]
    state.commits["empty"] = dict(state.commits[main])
    state.parents["empty"] = [main]
    state.refs[TEMPLATE_BRANCH] = "empty"
    state.pulls[:] = [_open_template_pull("empty")]
    onboard_github.api.sent.clear()

    planned = _run(onboard_github, only=frozenset({9, 11}))
    assert _row(planned, 9).state is RowState.PENDING, render_report(planned)
    assert onboard_github.writes() == []

    report = _run(onboard_github, confirm=True, only=frozenset({9, 11}))

    close_requests = [
        req
        for req in onboard_github.api.sent
        if req.method == "PATCH" and req.url.path.endswith("/pulls/1")
    ]
    assert len(close_requests) == 1
    assert close_requests[0].content == b'{"state":"closed"}' or close_requests[
        0
    ].content.decode() in (
        '{"state": "closed"}',
        '{"state":"closed"}',
    )
    assert _row(report, 9).state is RowState.APPLIED, render_report(report)
    assert "#1" in str(_row(report, 9).reason)
    assert "closed" in str(_row(report, 9).reason).lower()
    assert state.pulls[0]["state"] == "closed"

    onboard_github.api.sent.clear()
    again = _run(onboard_github, confirm=True, only=frozenset({9, 11}))
    assert _states(again) == {9: P, 11: P}, render_report(again)
    assert not any(
        req.method == "PATCH" and "/pulls/" in req.url.path for req in onboard_github.api.sent
    )


def test_template_pull_request_with_file_difference_stays_open(
    onboard_github: OnboardHarness, config: Any
) -> None:
    """A template pull request that still adds a baseline file stays open."""
    _onboarded(onboard_github, config)
    state = onboard_github.state
    main = state.refs["main"]
    without_file = {k: v for k, v in state.commits[main].items() if k != ".github/labels.yml"}
    state.commits["c_missing"] = without_file
    state.refs["main"] = "c_missing"
    state.commits["pr_head"] = dict(state.commits[main])
    state.parents["pr_head"] = ["c_missing"]
    state.refs[TEMPLATE_BRANCH] = "pr_head"
    state.pulls[:] = [_open_template_pull("pr_head")]
    onboard_github.api.sent.clear()

    report = _run(onboard_github, confirm=True, only=frozenset({9}))

    assert state.pulls[0]["state"] == "open"
    assert not any(
        req.method == "PATCH" and "/pulls/" in req.url.path for req in onboard_github.api.sent
    )
    assert _row(report, 9).state is not RowState.FAILED


def test_an_owned_path_that_reads_as_no_text_is_not_written(
    onboard_github: OnboardHarness,
) -> None:
    """A path that the default branch holds counts as held also when it is no text file, such as
    a folder or a link: only a 404 makes row 9 write an owned file."""
    state = onboard_github.state
    state.commits["c0"] = {**state.commits["c0"], "version.txt/current": "0.2.0\n"}

    report = _run(onboard_github, confirm=True, only=frozenset({9}), release_type="simple")

    assert _row(report, 9).state is RowState.APPLIED, render_report(report)
    assert "version.txt" not in _tree_paths(onboard_github)
    assert report.kept == ("file version.txt",)


def _as_repository(harness: OnboardHarness, repo: str) -> None:
    """The fake GitHub holds `repo` in place of REPO, onboarded, with a workflow label file of
    its own and an open template pull request that an earlier version opened."""
    state = harness.state
    state.repo = repo
    state.payload.update(full_name=repo, name=repo.partition("/")[2])
    state.onboard(release_flow=True)
    state.merge_state = "CLEAN"
    main = state.refs["main"]
    state.commits[main] = {
        **state.commits[main],
        ".github/labels.yml": "# the source\n",
    }
    state.commits["old"] = {**state.commits[main], ".github/labels.yml": "# a render\n"}
    state.refs[TEMPLATE_BRANCH] = "old"
    state.pulls.append(_open_template_pull("old"))


def _pull_row_writes(harness: OnboardHarness) -> list[str]:
    """Each write of the run to a route of row 9 or row 11, `gh pr merge` included."""
    routes = [route for route in ROUTES if route.row in {9, 11}]
    sent = [
        write
        for write in harness.writes()
        if any(route.matches(*write.split(" ", 1)) for route in routes)
    ]
    return [*sent, *(" ".join(call.argv) for call in harness.calls("merge"))]


_RENAMED_TEMPLATE = "example-org/renamed-templates"


@pytest.mark.parametrize(
    ("repo", "answered", "present"),
    [
        (TEMPLATE, TEMPLATE, TEMPLATE),
        (TEMPLATE.upper(), TEMPLATE.upper(), TEMPLATE),
        (_RENAMED_TEMPLATE, _RENAMED_TEMPLATE, _RENAMED_TEMPLATE),
        ("example-org/old-templates", TEMPLATE, TEMPLATE),
    ],
    ids=[
        "configured-name",
        "another-case",
        "new-name-after-a-rename",
        "old-name-of-the-run",
    ],
)
def test_the_template_repository_gets_no_template_pull_request(
    onboard_github: OnboardHarness, repo: str, answered: str, present: str
) -> None:
    """The template repository is the source of the files: rows 9 and 11 are skipped and send
    nothing, also after a rename that `github.template_repository` or the run does not name
    (#7873). `answered` is the name in the answer for `repo`, and `present` the name that GitHub
    gives the configured repository."""
    _as_repository(onboard_github, repo)
    onboard_github.state.payload["full_name"] = answered
    onboard_github.state.template_full_name = present

    report = _run(onboard_github, confirm=True, repo=repo, only=frozenset({9, 10, 11, 16}))

    rows = {number: _row(report, number) for number in (9, 11)}
    assert {number: row.state for number, row in rows.items()} == {
        9: RowState.SKIPPED,
        11: RowState.SKIPPED,
    }, render_report(report)
    assert all("template repository" in str(row.reason) for row in rows.values())
    assert _pull_row_writes(onboard_github) == []
    assert onboard_github.calls("checks") == []
    assert {_row(report, 10).state, _row(report, 16).state} == {P}


def test_the_configured_name_is_skipped_after_a_rename_that_follows_the_name_read(
    onboard_github: OnboardHarness,
) -> None:
    """The client reads the present name of the template one time. A later rename does not let row
    9 write to the repository that the setting names."""
    _run(onboard_github, only=frozenset({9}))
    _as_repository(onboard_github, TEMPLATE)
    onboard_github.state.payload["full_name"] = _RENAMED_TEMPLATE

    report = _run(onboard_github, confirm=True, repo=TEMPLATE, only=frozenset({9, 11}))

    assert _states(report) == {9: RowState.SKIPPED, 11: RowState.SKIPPED}, render_report(report)
    assert _pull_row_writes(onboard_github) == []


def test_a_plan_of_the_template_repository_reports_no_drift(
    onboard_github: OnboardHarness, config: Any
) -> None:
    """The nightly drift check counts no skipped row, so the template repository reads clean."""
    _as_repository(onboard_github, TEMPLATE)
    _store_hook_secret(onboard_github)
    config(service={"repos": [TEMPLATE]})

    report = _run(onboard_github, repo=TEMPLATE, only=frozenset(range(12)))

    counts = drift_counts(report)
    assert (counts.drift, counts.not_readable) == (0, 0), render_report(report)
    assert report.failing is False


def test_a_template_repository_that_cannot_be_read_gets_no_write(
    onboard_github: OnboardHarness,
) -> None:
    """Row 9 does not write while it cannot tell whether the repository is the template."""
    onboard_github.state.template_full_name = 500

    report = _run(onboard_github, confirm=True, only=frozenset({9, 11}))

    assert _row(report, 9).state is RowState.NOT_READABLE, render_report(report)
    assert _pull_row_writes(onboard_github) == []


def _set_leaf_repositories(config: Any, *leaves: str) -> None:
    """`github.leaf_repositories` of the run, beside the GitHub settings of the harness."""
    config(
        github={
            "template_repository": TEMPLATE,
            "leaf_repositories": list(leaves),
        }
    )


@pytest.mark.parametrize(
    ("repo", "answered", "leaf"),
    [
        (REPO, REPO, REPO),
        (REPO, REPO, REPO.upper()),
        ("example-org/old-name", REPO, REPO),
    ],
    ids=["configured-name", "another-case", "old-name-of-the-run"],
)
def test_a_leaf_repository_gets_no_template_file(
    onboard_github: OnboardHarness, config: Any, repo: str, answered: str, leaf: str
) -> None:
    """A repository of `github.leaf_repositories` takes no template file: rows 9 and 11 are
    skipped with the reason and send nothing, also when it lacks each file (#10498)."""
    _set_leaf_repositories(config, leaf)
    onboard_github.state.repo = repo
    onboard_github.state.payload["full_name"] = answered

    report = _run(onboard_github, confirm=True, repo=repo, only=frozenset({9, 11}))

    assert _states(report) == {9: RowState.SKIPPED, 11: RowState.SKIPPED}, render_report(report)
    assert all("github.leaf_repositories" in str(row.reason) for row in report.rows)
    assert onboard_github.writes() == []
    assert onboard_github.calls("merge") == []


def test_a_repository_that_is_no_leaf_keeps_its_template_pull_request(
    onboard_github: OnboardHarness, config: Any
) -> None:
    """The setting exempts only the repositories that it names (#10498)."""
    _set_leaf_repositories(config, "example-org/leaf")

    report = _run(onboard_github, only=frozenset({9}))

    assert _row(report, 9).state is RowState.PENDING, render_report(report)


@pytest.mark.parametrize("entry", ["devtools", "example-org/a/b"])
def test_a_leaf_repository_is_an_owner_and_a_name(entry: str) -> None:
    """An entry that names no repository would exempt nothing, so the setting refuses it."""
    with pytest.raises(ValueError, match=r"github\.leaf_repositories"):
        GitHubConfig(leaf_repositories=[entry])


def _fake_kustomize_overrides(harness: OnboardHarness) -> None:
    """Double `kubectl kustomize` at the process edge without starting a real kubectl (ADR 0056)."""

    def _run_kustomize(call: Any) -> Any:
        import subprocess as stdlib_subprocess

        target = Path(call.argv[2])
        kust = yaml.safe_load((target / "kustomization.yaml").read_text(encoding="utf-8"))
        patches = kust.get("patches") or []
        if patches:
            return stdlib_subprocess.CompletedProcess(
                list(call.argv), 0, str(patches[0]["patch"]), ""
            )
        rendered: list[str] = []
        for res in kust.get("resources") or []:
            candidate = (target / res).resolve()
            cm_path = candidate / "configmap-overrides.yaml" if candidate.is_dir() else candidate
            if cm_path.is_file():
                rendered.append(cm_path.read_text(encoding="utf-8"))
        return stdlib_subprocess.CompletedProcess(list(call.argv), 0, "\n---\n".join(rendered), "")

    harness.processes.answer(
        lambda call: (
            len(call.argv) > 2
            and Path(call.argv[0]).name == "kubectl"
            and call.argv[1] == "kustomize"
        ),
        ProcessAnswer(side_effect=_run_kustomize),
    )


def _seed_overrides_tree(harness: OnboardHarness, k8s_dir: Path, repos: list[str]) -> None:
    """Write a Kustomize-rendered `devops` Application overlay holding `repos` in
    `devops-cli-config-overrides`, answered at the `kubectl kustomize` process edge (#7874)."""
    devops_base = k8s_dir / "devops-base"
    devops_base.mkdir(parents=True, exist_ok=True)
    (devops_base / "kustomization.yaml").write_text(
        "resources:\n  - configmap-overrides.yaml\n", encoding="utf-8"
    )
    (devops_base / "configmap-overrides.yaml").write_text(
        yaml.safe_dump(
            {
                "apiVersion": "v1",
                "kind": "ConfigMap",
                "metadata": {
                    "name": "devops-cli-config-overrides",
                    "namespace": "devops",
                },
                "data": {"overrides.yaml": "{}\n"},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    patch = yaml.safe_dump(
        {
            "apiVersion": "v1",
            "kind": "ConfigMap",
            "metadata": {"name": "devops-cli-config-overrides", "namespace": "devops"},
            "data": {"overrides.yaml": yaml.safe_dump({"service": {"repos": repos}})},
        },
        sort_keys=False,
    )
    app_doc = {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Application",
        "metadata": {"name": "devops", "namespace": "argocd"},
        "spec": {
            "source": {
                "path": str(devops_base.relative_to(k8s_dir.parent)),
                "kustomize": {
                    "patches": [
                        {
                            "target": {
                                "kind": "ConfigMap",
                                "name": "devops-cli-config-overrides",
                            },
                            "patch": patch,
                        }
                    ]
                },
            }
        },
    }
    (k8s_dir / "argocd" / "apps").mkdir(parents=True, exist_ok=True)
    (k8s_dir / "argocd" / "apps" / "devops.yaml").write_text(
        yaml.safe_dump(app_doc, sort_keys=False), encoding="utf-8"
    )
    _fake_kustomize_overrides(harness)


def test_row_13_returns_pending_when_local_service_repos_holds_repo_but_rendered_overrides_lacks_it(
    onboard_github: OnboardHarness, infra_checkout: Path, config: Any
) -> None:
    """Row 13 is PENDING naming `devops-cli-config-overrides` when local `service.repos` has the
    repo but the rendered overrides ConfigMap lacks it (#7874)."""
    config(service={"repos": [REPO]})
    _seed_overrides_tree(onboard_github, infra_checkout, ["example-org/other"])

    report = _run(onboard_github, only=frozenset({13}))

    row = _row(report, 13)
    assert row.state is RowState.PENDING
    assert any("devops-cli-config-overrides" in change for change in row.changes), row.changes


def test_row_13_returns_present_only_when_both_local_and_rendered_overrides_hold_repo(
    onboard_github: OnboardHarness, infra_checkout: Path, config: Any
) -> None:
    """Row 13 returns PRESENT with no changes or person steps only when both lists hold REPO
    (#7874)."""
    config(service={"repos": [REPO]})
    _seed_overrides_tree(onboard_github, infra_checkout, [REPO])

    for confirm in (False, True):
        report = _run(onboard_github, confirm=confirm, only=frozenset({13}))
        row = _row(report, 13)
        assert (row.state, row.changes, row.steps) == (RowState.PRESENT, (), ())


def test_row_13_confirm_returns_person_step_for_overrides_without_deploying(
    onboard_github: OnboardHarness, infra_checkout: Path, config: Any
) -> None:
    """On `--confirm`, when local `service.repos` holds the repo and rendered overrides lack it,
    row 13 returns PERSON naming `devops-cli-config-overrides` and runs no deploy (#7874)."""
    config(service={"repos": [REPO]})
    _seed_overrides_tree(onboard_github, infra_checkout, [])

    report = _run(onboard_github, confirm=True, only=frozenset({13}))

    row = _row(report, 13)
    assert row.state is RowState.PERSON
    assert any("devops-cli-config-overrides" in step.text for step in row.agent_steps), (
        row.agent_steps
    )
    assert not any("devops-cli-config-overrides" in step.text for step in row.steps), row.steps
    assert onboard_github.calls("push-secrets") == []
    assert onboard_github.calls("deploy-stack") == []


def test_row_13_without_environment_tree_is_not_present_and_accepts_k8s_dir(
    onboard_github: OnboardHarness, config: Any, tmp_path: Path
) -> None:
    """Without an environment tree holding rendered overrides, row 13 is PERSON naming
    `infra.repos` or `--k8s-dir`, and passing `k8s_dir` overrides detection (#7874)."""
    config(service={"repos": [REPO]}, infra={"repos": []})

    missing_tree = _run(onboard_github, only=frozenset({13}))

    row = _row(missing_tree, 13)
    assert row.state is RowState.PERSON
    assert any(
        "infra.repos" in step.text and "--k8s-dir" in step.text for step in row.agent_steps
    ), row.agent_steps

    alt_repo = tmp_path / "alt-infra"
    alt_k8s = alt_repo / "k8s"
    _seed_overrides_tree(onboard_github, alt_k8s, [REPO])
    with_flag = onboard_repository(
        OnboardOptions(
            repo=RepoRef(REPO),
            confirm=False,
            workdir=onboard_github.workdir,
            only=frozenset({13}),
            k8s_dir=alt_k8s,
        ),
        session=get_github_session(),
        settings=load_settings(),
    )
    assert _row(with_flag, 13).state is RowState.PRESENT


def test_onboard_docs_row_13_names_rendered_overrides_configmap() -> None:
    """Row 13 of `docs/repos/onboard.md` names `devops-cli-config-overrides` and the rendered
    environment tree (#7874)."""
    from tests.support.paths import REPO_ROOT

    doc = (REPO_ROOT / "docs" / "repos" / "onboard.md").read_text(encoding="utf-8")
    row13_line = next(line for line in doc.splitlines() if line.startswith("| 13 | Service |"))
    assert "devops-cli-config-overrides" in row13_line
    assert "environment tree" in row13_line
    assert "rendered" in row13_line


def test_row_13_reads_plain_folder_overlay_mixed_docs_and_root_kustomization(
    onboard_github: OnboardHarness, infra_checkout: Path, config: Any
) -> None:
    """Row 13 handles plain resource folders, mixed YAML docs, malformed override payloads, path
    traversal/remote apps, and direct root kustomization trees without `argocd/apps` (#7874)."""
    config(service={"repos": [REPO]})
    infra_repo = infra_checkout.parent
    plain_dir = infra_checkout / "plain-overrides"
    plain_dir.mkdir(parents=True)
    (plain_dir / "deployment.yaml").write_text(
        "apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: web\n", encoding="utf-8"
    )
    (plain_dir / "configmap-overrides.yaml").write_text(
        yaml.safe_dump(
            {
                "apiVersion": "v1",
                "kind": "ConfigMap",
                "metadata": {"name": "devops-cli-config-overrides", "namespace": "devops"},
                "data": {"overrides.yaml": "{}\n"},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    apps_dir = infra_checkout / "argocd" / "apps"
    other_dir = infra_checkout / "other-dir"
    other_dir.mkdir()
    (other_dir / "kustomization.yaml").write_text("resources: []\n", encoding="utf-8")
    (apps_dir / "a-remote.yaml").write_text(
        yaml.safe_dump(
            {
                "apiVersion": "argoproj.io/v1alpha1",
                "kind": "Application",
                "metadata": {"name": "a-remote", "namespace": "argocd"},
                "spec": {
                    "source": {
                        "repoURL": "https://github.com/example-org/infra.git",
                        "path": "missing-remote",
                    }
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (apps_dir / "b-escape.yaml").write_text(
        yaml.safe_dump(
            {
                "apiVersion": "argoproj.io/v1alpha1",
                "kind": "Application",
                "metadata": {"name": "b-escape", "namespace": "argocd"},
                "spec": {"source": {"path": "../../outside"}},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (apps_dir / "c-other.yaml").write_text(
        yaml.safe_dump(
            {
                "apiVersion": "argoproj.io/v1alpha1",
                "kind": "Application",
                "metadata": {"name": "c-other", "namespace": "argocd"},
                "spec": {"source": {"path": "k8s/other-dir"}},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    onboard_github.processes.answer(
        lambda call: "remote.origin.url" in call.argv,
        ProcessAnswer(stdout="https://github.com/example-org/infra.git\n"),
    )

    payloads = iter(
        [
            yaml.safe_dump(["not-a-mapping"]),
            yaml.safe_dump({"service": {"repos": "not-a-list"}}),
            yaml.safe_dump({"service": {"repos": [REPO]}}),
        ]
    )

    def _mixed_kustomize(call: Any) -> Any:
        import subprocess as stdlib_subprocess

        target = Path(call.argv[2])
        if target.name == "other-dir":
            return stdlib_subprocess.CompletedProcess(list(call.argv), 0, "", "")
        docs = [
            {"apiVersion": "apps/v1", "kind": "Deployment", "metadata": {"name": "web"}},
            {"apiVersion": "v1", "kind": "ConfigMap", "metadata": "not-a-mapping"},
            {"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": "unrelated"}},
            {
                "apiVersion": "v1",
                "kind": "ConfigMap",
                "metadata": {"name": "devops-cli-config-overrides-hash", "namespace": "devops"},
                "data": {"overrides.yaml": next(payloads)},
            },
        ]
        return stdlib_subprocess.CompletedProcess(
            list(call.argv), 0, yaml.safe_dump_all(docs, sort_keys=False), ""
        )

    onboard_github.processes.answer(
        lambda call: Path(call.argv[0]).name == "kubectl" and "kustomize" in call.argv,
        ProcessAnswer(side_effect=_mixed_kustomize),
    )

    def _write_devops_app(patch_text: str) -> None:
        (apps_dir / "devops.yaml").write_text(
            yaml.safe_dump(
                {
                    "apiVersion": "argoproj.io/v1alpha1",
                    "kind": "Application",
                    "metadata": {"name": "devops", "namespace": "argocd"},
                    "spec": {
                        "source": {
                            "path": str(plain_dir.relative_to(infra_repo)),
                            "kustomize": {
                                "patches": [{"target": {"kind": "ConfigMap"}, "patch": patch_text}]
                            },
                        }
                    },
                },
                sort_keys=False,
            ),
            encoding="utf-8",
        )

    _write_devops_app("patch-1")
    first = _row(_run(onboard_github, only=frozenset({13})), 13)
    second = _row(_run(onboard_github, only=frozenset({13})), 13)
    assert (first.state, second.state) == (RowState.PENDING, RowState.PENDING)

    shutil.rmtree(apps_dir)
    (infra_checkout / "kustomization.yaml").write_text(
        "resources:\n  - plain-overrides/configmap-overrides.yaml\n", encoding="utf-8"
    )
    root_row = _row(_run(onboard_github, only=frozenset({13})), 13)
    assert root_row.state is RowState.PRESENT


@pytest.mark.parametrize("confirm", [False, True])
def test_row_13_handles_invalid_k8s_dir_and_kustomize_failure(
    onboard_github: OnboardHarness, infra_checkout: Path, config: Any, tmp_path: Path, confirm: bool
) -> None:
    """Invalid `--k8s-dir` and `kubectl kustomize` errors surface cleanly as PERSON guidance
    rather than crashing row 13 (#7874)."""
    config(service={"repos": [REPO]})
    invalid = onboard_repository(
        OnboardOptions(
            repo=RepoRef(REPO),
            confirm=confirm,
            workdir=onboard_github.workdir,
            only=frozenset({13}),
            k8s_dir=tmp_path / "does-not-exist",
        ),
        session=get_github_session(),
        settings=load_settings(),
    )
    assert _row(invalid, 13).state is RowState.PERSON

    shutil.rmtree(infra_checkout / "argocd")
    (infra_checkout / "kustomization.yaml").write_text("resources: []\n", encoding="utf-8")
    onboard_github.processes.answer(
        lambda call: Path(call.argv[0]).name == "kubectl" and "kustomize" in call.argv,
        ProcessAnswer(returncode=1, stderr="kustomize exploded"),
    )
    failed = _row(_run(onboard_github, confirm=confirm, only=frozenset({13})), 13)
    assert failed.state is RowState.PERSON
    assert "kustomize exploded" in (failed.reason or "")


def test_row_13_confirm_adds_new_repo_and_adds_deploy_step_without_tree(
    onboard_github: OnboardHarness, config: Any
) -> None:
    """Confirming row 13 for a new repo with `deploy=False` updates `service.repos` and appends
    both the deploy instruction and overrides merge instruction (#7874)."""
    config(service={"repos": []}, infra={"repos": []})

    report = onboard_repository(
        OnboardOptions(
            repo=RepoRef(REPO),
            confirm=True,
            deploy=False,
            workdir=onboard_github.workdir,
            only=frozenset({13}),
        ),
        session=get_github_session(),
        settings=load_settings(),
    )

    row = _row(report, 13)
    assert row.state is RowState.APPLIED
    assert any("deploy-stack" in step.text for step in row.agent_steps), row.agent_steps
    assert any("devops-cli-config-overrides" in step.text for step in row.agent_steps), (
        row.agent_steps
    )
    assert not any("deploy-stack" in step.text for step in row.steps), row.steps
    assert not any("devops-cli-config-overrides" in step.text for step in row.steps), row.steps


def test_agent_steps_exclude_merge_and_render_before_person_steps(
    onboard_github: OnboardHarness, config: Any
) -> None:
    """Services entry, deploy, and overrides move to Agent steps with command, limit, review, and
    no merge wording, rendered before Person steps (#8262)."""
    config(service={"repos": []}, infra={"repos": []})
    onboard_github.state.installed = False

    report = onboard_repository(
        OnboardOptions(
            repo=RepoRef(REPO),
            confirm=True,
            deploy=False,
            service=True,
            workdir=onboard_github.workdir,
            only=frozenset({7, 13, 14}),
        ),
        session=get_github_session(),
        settings=load_settings(),
    )

    assert report.agent_steps
    assert report.person_steps
    for step in report.agent_steps:
        rendered = step.summary().lower()
        assert step.command
        assert step.limit in rendered
        assert "second agent" in step.review.lower()
        assert "merge" not in rendered
    assert any("k8s/services/app.yaml" in step.text for step in report.agent_steps)
    assert any("deploy-stack" in step.text for step in report.agent_steps)
    assert any("devops-cli-config-overrides" in step.text for step in report.agent_steps)
    assert all(
        needle not in step.text
        for step in report.person_steps
        for needle in ("k8s/services/app.yaml", "deploy-stack", "devops-cli-config-overrides")
    )
    rendered_report = render_report(report)
    assert rendered_report.index("Agent steps:") < rendered_report.index("Person steps:")


def test_person_steps_stay_with_a_person(onboard_github: OnboardHarness, config: Any) -> None:
    """App install, token scope, App webhook URL, paid plan rulesets, and PR merge remain Person
    steps (#8262)."""
    from devops_cli.github.onboard.service_rows import webhook_url_step

    config(
        service={"repos": [REPO], "webhook_url": "https://service.example.com/hooks"},
    )
    onboard_github.state.installed = False
    onboard_github.state.scopes = "repo"
    onboard_github.state.private = True
    onboard_github.state.rulesets_forbidden = True
    onboard_github.state.payload.update(private=True, visibility="private")

    report = _run(onboard_github)
    person_texts = [step.text for step in report.person_steps]
    assert any("example-service" in t for t in person_texts)
    assert any("gh auth refresh" in t for t in person_texts)
    assert any("Free plan" in t for t in person_texts)
    assert "webhook" in webhook_url_step().text.lower()


def _reads_at(harness: OnboardHarness, ref: str) -> list[str]:
    """Each path of REPO that a contents request read at the commit `ref`."""
    prefix = f"/repos/{REPO}/contents/"
    return [
        request.url.path.removeprefix(prefix)
        for request in harness.api.sent
        if request.url.path.startswith(prefix) and request.url.params.get("ref") == ref
    ]


def test_row_9_compares_the_template_files_with_one_tree_read(
    onboard_github: OnboardHarness, config: Any
) -> None:
    """A read of each file waits for its turn on the request ledger, so a plan of each repository
    of the project review passed its time limit (#10497)."""
    _onboarded(onboard_github, config)
    head = onboard_github.state.refs["main"]
    tree = onboard_github.state.commits[head]
    tree["AGENTS.md"] = "our own guide\n"
    del tree["CLAUDE.md"]
    onboard_github.api.sent.clear()

    report = _run(onboard_github)

    row = _row(report, 9)
    assert row.changes == ("add CLAUDE.md",), render_report(report)
    assert any("AGENTS.md" in item for item in report.kept), render_report(report)
    assert "AGENTS.md" not in _reads_at(onboard_github, head)
    assert (
        sum(
            request.url.path == f"/repos/{REPO}/git/trees/{head}"
            for request in onboard_github.api.sent
        )
        == 1
    )


def test_row_9_reads_the_path_that_a_cut_tree_does_not_name(
    onboard_github: OnboardHarness, config: Any
) -> None:
    _onboarded(onboard_github, config)
    head = onboard_github.state.refs["main"]
    onboard_github.state.tree_limit = 1
    onboard_github.api.sent.clear()

    report = _run(onboard_github)

    assert _row(report, 9).state is P, render_report(report)
    assert "AGENTS.md" in _reads_at(onboard_github, head)


def test_row_9_lists_each_file_for_a_default_branch_whose_commit_holds_none(
    onboard_github: OnboardHarness,
) -> None:
    onboard_github.state.commits[onboard_github.state.refs["main"]] = {}

    report = _run(onboard_github)

    row = _row(report, 9)
    assert row.state is RowState.PENDING, render_report(report)
    assert "add AGENTS.md" in row.changes


def _row_6_run(harness: OnboardHarness, **options: Any) -> OnboardReport:
    """Row 6 alone, confirmed (#6769)."""
    return _run(harness, confirm=True, only=frozenset({6}), **options)


def test_row_6_fails_and_writes_nothing_when_github_refuses_the_release_key(
    onboard_github: OnboardHarness,
) -> None:
    _release_environment(onboard_github)
    onboard_github.state.release_app_refused = True

    report = _row_6_run(onboard_github)

    assert _row(report, 6).state is RowState.FAILED, render_report(report)
    assert "refused the release key" in str(_row(report, 6).reason)
    assert onboard_github.calls("PUT") == []
    assert onboard_github.writes() == []


def test_row_6_fails_and_writes_nothing_when_the_release_app_is_not_installed(
    onboard_github: OnboardHarness,
) -> None:
    _release_environment(onboard_github)
    onboard_github.state.installed = False

    report = _row_6_run(onboard_github)

    assert _row(report, 6).state is RowState.FAILED, render_report(report)
    assert "not installed" in str(_row(report, 6).reason)
    assert onboard_github.calls("PUT") == []
    assert onboard_github.writes() == []


def test_row_6_fails_and_names_the_missing_client_id_variable(
    onboard_github: OnboardHarness,
) -> None:
    _release_environment(onboard_github)
    onboard_github.state.environments["release"].variables.clear()

    report = _row_6_run(onboard_github)

    assert _row(report, 6).state is RowState.FAILED, render_report(report)
    assert "RELEASE_APP_CLIENT_ID" in str(_row(report, 6).reason)
    assert onboard_github.calls("PUT") == []
    assert onboard_github.writes() == []


@pytest.mark.parametrize("from_file", [True, False], ids=["--release-key-file", "credential"])
def test_row_6_checks_the_key_before_the_seal_and_records_its_fingerprint_after(
    onboard_github: OnboardHarness, tmp_path: Path, from_file: bool
) -> None:
    import base64
    import hashlib

    from cryptography.hazmat.primitives import serialization

    _release_environment(onboard_github)
    options: dict[str, Any] = {}
    if from_file:
        key_file = tmp_path / "release.pem"
        key_file.write_text(RELEASE_KEY, encoding="utf-8")
        options["release_key_file"] = key_file

    report = _row_6_run(onboard_github, **options)

    assert _states(report) == {6: RowState.APPLIED}, render_report(report)
    public = (
        serialization.load_pem_private_key(RELEASE_KEY.encode(), password=None)
        .public_key()
        .public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    )
    expected = "SHA256:" + base64.b64encode(hashlib.sha256(public).digest()).decode()
    variables = onboard_github.state.environments["release"].variables
    assert variables["RELEASE_APP_KEY_FINGERPRINT"] == expected
    paths = [request.url.path for request in onboard_github.api.sent]
    app = paths.index("/app")
    installation = paths.index(f"/repos/{REPO}/installation")
    variable = next(
        index
        for index, request in enumerate(onboard_github.api.sent)
        if request.method == "POST" and request.url.path.endswith("/variables")
    )
    seal = next(
        index for index, call in enumerate(onboard_github.processes.calls) if "PUT" in call.argv
    )
    assert app < installation < variable
    assert seal >= 0


def test_row_6_fails_when_the_release_app_has_another_client_id(
    onboard_github: OnboardHarness,
) -> None:
    _release_environment(onboard_github)
    onboard_github.state.environments["release"].variables["RELEASE_APP_CLIENT_ID"] = "Iv23other"

    report = _row_6_run(onboard_github)

    assert _row(report, 6).state is RowState.FAILED, render_report(report)
    assert "Iv23other" in str(_row(report, 6).reason)
    assert onboard_github.writes() == []


def test_row_6_updates_a_different_fingerprint_and_keeps_an_equal_one(
    onboard_github: OnboardHarness,
) -> None:
    _release_environment(onboard_github)
    variables = onboard_github.state.environments["release"].variables
    variables["RELEASE_APP_KEY_FINGERPRINT"] = "SHA256:old"

    _row_6_run(onboard_github)

    assert variables["RELEASE_APP_KEY_FINGERPRINT"] != "SHA256:old"
    assert onboard_github.writes()[-1].startswith("PATCH ")
    onboard_github.state.environments["release"].secrets.clear()

    second = _run(onboard_github, confirm=True, only=frozenset({6}), rotate_release_key=True)

    assert _states(second) == {6: RowState.APPLIED}, render_report(second)
    assert [w for w in onboard_github.writes() if "variables" in w] == [
        "PATCH /repos/example-org/app/environments/release/variables/RELEASE_APP_KEY_FINGERPRINT"
    ]


def test_row_6_fails_when_github_refuses_the_seal_of_a_good_key(
    onboard_github: OnboardHarness,
) -> None:
    _release_environment(onboard_github)
    onboard_github.processes.answer(
        lambda call: call.argv[:4] == ("gh", "api", "-X", "PUT"),
        ProcessAnswer(returncode=1, stderr="refused"),
    )

    report = _row_6_run(onboard_github)

    assert _row(report, 6).state is RowState.FAILED, render_report(report)
    assert "GitHub refused RELEASE_APP_PRIVATE_KEY" in str(_row(report, 6).reason)
    assert (
        "RELEASE_APP_KEY_FINGERPRINT" not in onboard_github.state.environments["release"].variables
    )
