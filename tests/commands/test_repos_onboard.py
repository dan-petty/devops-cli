"""The command `devops repos onboard`: its modes, its output and its exit code (#6773)."""

from __future__ import annotations

import json
import shutil
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml

from devops_cli.github.onboard.run import ROW_NAMES
from devops_cli.telemetry.exporter import OtlpSignal
from devops_cli.telemetry.instruments import COMMAND_TOTAL, GITHUB_REQUESTS_TOTAL
from tests.support.fakes.github import API, github_json
from tests.support.fakes.otlp import FakeCollector, metric_points
from tests.support.github_repository import (
    REPO,
    WEBHOOK_URL,
    OnboardHarness,
    RepositoryState,
)

OTHER = "example-org/other"
CRONJOB_REPOS_DRIFT = (
    Path(__file__).resolve().parents[2] / "k8s" / "devops" / "cronjob-repos-drift.yaml"
)
# The token exchange of the Service App of the harness (installation 42).
MINT = "/app/installations/42/access_tokens"


def _onboarded(harness: OnboardHarness, state: RepositoryState) -> None:
    """`state` as a confirmed run leaves it, with the App webhook configured."""
    state.onboard(release_flow=True)
    state.app_hook_config = {"url": WEBHOOK_URL, "content_type": "json", "secret": "********"}


def test_a_dry_run_sends_no_request_and_lists_the_routes(
    cli: Callable[..., Any], onboard_github: OnboardHarness
) -> None:
    result = cli("repos", "onboard", REPO, "--dry-run")

    assert result.exit_code == 0, result.output
    assert onboard_github.api.sent == []
    assert onboard_github.processes.calls == []
    assert f"POST /repos/{REPO}/labels" in result.stdout
    assert "owner: person config" in result.stdout


def test_two_modes_are_refused(cli: Callable[..., Any], onboard_github: OnboardHarness) -> None:
    result = cli("repos", "onboard", REPO, "--plan", "--confirm")

    assert result.exit_code == 2
    assert "--plan, --dry-run and --confirm" in result.output
    assert onboard_github.api.sent == []


def test_all_refuses_confirm(cli: Callable[..., Any], onboard_github: OnboardHarness) -> None:
    result = cli("repos", "onboard", "--all", "--confirm")

    assert result.exit_code == 2
    assert "--all checks the drift only" in result.output
    assert onboard_github.api.sent == []


def test_an_onboarded_repository_exits_0_with_no_person_step(
    cli: Callable[..., Any],
    onboard_github: OnboardHarness,
    config: Callable[..., Any],
    tmp_path: Path,
) -> None:
    import subprocess as stdlib_subprocess

    import yaml

    from tests.support.fakes.process import ProcessAnswer

    _onboarded(onboard_github, onboard_github.state)
    infra = tmp_path / "infra"
    (infra / ".git").mkdir(parents=True)
    (infra / ".devops").mkdir()
    (infra / ".devops" / "project.toml").write_text('[kubernetes]\ndir = "k8s"\n', encoding="utf-8")
    (infra / "k8s" / "argocd" / "apps").mkdir(parents=True)
    (infra / "k8s" / "devops").mkdir(parents=True)
    (infra / "k8s" / "devops" / "kustomization.yaml").write_text(
        "resources:\n  - configmap-overrides.yaml\n", encoding="utf-8"
    )
    (infra / "k8s" / "devops" / "configmap-overrides.yaml").write_text(
        yaml.safe_dump(
            {
                "apiVersion": "v1",
                "kind": "ConfigMap",
                "metadata": {"name": "devops-cli-config-overrides", "namespace": "devops"},
                "data": {"overrides.yaml": yaml.safe_dump({"service": {"repos": [REPO]}})},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (infra / "k8s" / "argocd" / "apps" / "devops.yaml").write_text(
        yaml.safe_dump(
            {
                "apiVersion": "argoproj.io/v1alpha1",
                "kind": "Application",
                "metadata": {"name": "devops", "namespace": "argocd"},
                "spec": {"source": {"path": "k8s/devops"}},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    onboard_github.processes.answer(
        lambda call: (
            len(call.argv) > 2
            and Path(call.argv[0]).name == "kubectl"
            and call.argv[1] == "kustomize"
        ),
        ProcessAnswer(
            side_effect=lambda call: stdlib_subprocess.CompletedProcess(
                list(call.argv),
                0,
                (infra / "k8s" / "devops" / "configmap-overrides.yaml").read_text(encoding="utf-8"),
                "",
            )
        ),
    )
    config(
        service={"repos": [REPO]},
        infra={"repos": [{"repo": "example-org/infra", "path": str(infra)}]},
    )

    result = cli("repos", "onboard", REPO)

    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines()[0] == f"# Onboarding of {REPO} at v0.3.0"
    assert result.stdout.rstrip().endswith("Person steps: none.")

    with_flag = cli("repos", "onboard", REPO, "--k8s-dir", str(infra / "k8s"), "--only", "13")
    assert with_flag.exit_code == 0, with_flag.output
    assert "13. Service: present" in with_flag.stdout


def test_only_one_row(cli: Callable[..., Any], onboard_github: OnboardHarness) -> None:
    result = cli("repos", "onboard", REPO, "--only", "8")

    rows = [line for line in result.stdout.splitlines() if line[:1].isdigit()]
    assert rows == ["8. Labels: pending"]
    assert result.exit_code == 1


@pytest.mark.parametrize("only", ["1", "2", "5", "0,3,5"])
def test_only_refuses_a_row_of_the_opentofu_root(
    cli: Callable[..., Any], onboard_github: OnboardHarness, only: str
) -> None:
    """An OpenTofu root holds the settings of rows 1, 2 and 5 (ADR 0041), so the command names the
    root and sends no request."""
    result = cli("repos", "onboard", REPO, "--only", only)

    assert result.exit_code == 2, result.output
    message = " ".join(result.output.split())
    assert f"no row {only[-1]}:" in message
    assert "tf/github/<owner>" in message
    assert "dan-petty/homelab" in message
    assert onboard_github.api.sent == []


@pytest.mark.parametrize("option", [("--create",), ("--visibility", "public")], ids=lambda o: o[0])
def test_the_command_creates_no_repository(
    cli: Callable[..., Any], onboard_github: OnboardHarness, option: tuple[str, ...]
) -> None:
    result = cli("repos", "onboard", REPO, *option)

    assert result.exit_code == 2, result.output
    assert f"No such option: {option[0]}" in result.output
    assert onboard_github.api.sent == []


def test_a_missing_repository_exits_1_and_names_the_opentofu_root(
    cli: Callable[..., Any], onboard_github: OnboardHarness
) -> None:
    onboard_github.state.exists = False

    result = cli("repos", "onboard", REPO, "--confirm")

    assert result.exit_code == 1, result.output
    assert "0. Preflight: failed (GitHub has no repository of this name)" in result.stdout
    assert "`tf/github/example-org`" in result.stdout
    assert onboard_github.writes() == []


def test_the_nightly_drift_job_passes_arguments_that_the_command_takes(
    cli: Callable[..., Any],
    onboard_github: OnboardHarness,
    config: Callable[..., Any],
    otlp: FakeCollector,
) -> None:
    """The arguments of CronJob `repos-drift` run each row of the drift check over
    `service.repos`, and the check of a repository that needs no change is clean."""
    manifest = yaml.safe_load(CRONJOB_REPOS_DRIFT.read_text(encoding="utf-8"))
    pod = manifest["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    _onboarded(onboard_github, onboard_github.state)
    config(service={"repos": [REPO]})

    result = cli(*pod["containers"][0]["args"])

    assert result.exit_code == 0, result.output
    rows = [int(line.split(".")[0]) for line in result.stdout.splitlines() if line[:1].isdigit()]
    assert rows == [number for number in ROW_NAMES if number <= 11]
    assert _drift_points(otlp) == {(REPO, "drift"): 0, (REPO, "not_readable"): 0}
    assert {request.method for request in onboard_github.api.sent} == {"GET"}


def test_only_takes_the_openspec_row(
    cli: Callable[..., Any], onboard_github: OnboardHarness
) -> None:
    result = cli("repos", "onboard", REPO, "--plan", "--only", "16")

    rows = [line for line in result.stdout.splitlines() if line[:1].isdigit()]
    assert len(rows) == 1
    assert rows[0].startswith("16. OpenSpec: missing")
    assert result.exit_code == 1

    refused = cli("repos", "onboard", REPO, "--plan", "--only", "17")

    assert refused.exit_code == 2
    assert "row numbers from 0 to 16" in refused.output


def _default_webhook_url() -> Any:
    """The default of `service.webhook_url`, read from the field, so a test meets no constant."""
    from devops_cli.config.settings import ServiceConfig

    return ServiceConfig.model_fields["webhook_url"].default


def _hook_requests(harness: OnboardHarness) -> list[str]:
    """Each request to GitHub that a repository hooks route answers, as `<method> <path>`."""
    return [
        f"{request.method} {request.url.path}"
        for request in harness.api.sent
        if request.url.path.startswith(f"/repos/{REPO}/hooks")
    ]


def test_a_default_webhook_url_gives_a_step_that_changes_no_config_file(
    cli: Callable[..., Any], onboard_github: OnboardHarness, config: Callable[..., Any]
) -> None:
    """An agent does the step, and an agent never changes the config file (AGENTS.md rule 12): the
    step gives the URL through the variable of the setting, not through `devops config set`
    (#7785)."""
    from devops_cli.config.env import setting_variables

    _onboarded(onboard_github, onboard_github.state)
    config(service={"repos": [REPO], "webhook_url": _default_webhook_url()})

    result = cli("repos", "onboard", "--all", "--plan")

    steps = "".join(result.stdout.split("Person steps:")[-1].split())
    assert result.exit_code == 0, result.output
    assert "12. Webhook: person" in result.stdout
    assert "service.webhook_url" in steps
    assert setting_variables()["service.webhook_url"] in steps
    assert "devopsconfigset" not in steps
    assert _hook_requests(onboard_github) == []


def test_a_confirm_with_the_default_webhook_url_writes_no_hook(
    cli: Callable[..., Any], onboard_github: OnboardHarness, config: Callable[..., Any]
) -> None:
    _onboarded(onboard_github, onboard_github.state)
    config(service={"repos": [REPO], "webhook_url": _default_webhook_url()})

    result = cli("repos", "onboard", REPO, "--confirm", "--only", "12")

    assert result.exit_code == 0, result.output
    assert "12. Webhook: person" in result.stdout
    assert _hook_requests(onboard_github) == []


def test_the_drift_check_reads_every_service_repository(
    cli: Callable[..., Any], onboard_github: OnboardHarness, config: Callable[..., Any]
) -> None:
    other = RepositoryState(OTHER)
    onboard_github.api.serve(other.answer)
    _onboarded(onboard_github, onboard_github.state)
    _onboarded(onboard_github, other)
    other.immutable_releases = False
    config(service={"repos": [REPO, OTHER]})

    result = cli("repos", "onboard", "--all", "--plan")

    assert result.exit_code == 1, result.output
    assert f"# Onboarding of {REPO} at v0.3.0" in result.stdout
    assert f"# Onboarding of {OTHER} at v0.3.0" in result.stdout
    assert "   - immutable_releases: true" in result.stdout
    assert {request.method for request in onboard_github.api.sent} == {"GET"}


# The gauge of the drift check (#6783), read by its name, so the tests import no name of the change.
DRIFT_GAUGE = "devops_cli_repos_drift_rows"


def _drift_points(otlp: FakeCollector) -> dict[tuple[str, str], float]:
    """The last value of each series of the drift gauge, by repository and state."""
    return {(labels["repo"], labels["state"]): value for labels, value in otlp.points(DRIFT_GAUGE)}


def _state_lines(stdout: str) -> list[str]:
    return [line for line in stdout.splitlines() if line.startswith("Drift check of ")]


def test_a_pending_change_gives_the_drift_report(
    cli: Callable[..., Any],
    onboard_github: OnboardHarness,
    config: Callable[..., Any],
    otlp: FakeCollector,
) -> None:
    _onboarded(onboard_github, onboard_github.state)
    onboard_github.state.immutable_releases = False
    config(service={"repos": [REPO]})

    result = cli("repos", "onboard", "--all", "--plan")

    points = _drift_points(otlp)
    assert result.exit_code == 1, result.output
    assert points[(REPO, "drift")] > 0
    assert points[(REPO, "not_readable")] == 0
    assert [line.split(" (")[0] for line in _state_lines(result.stdout)] == [
        f"Drift check of {REPO}: drift"
    ]


def test_no_change_gives_no_drift_report(
    cli: Callable[..., Any],
    onboard_github: OnboardHarness,
    config: Callable[..., Any],
    otlp: FakeCollector,
) -> None:
    _onboarded(onboard_github, onboard_github.state)
    config(service={"repos": [REPO]})

    result = cli("repos", "onboard", "--all", "--plan")

    assert result.exit_code == 0, result.output
    assert _drift_points(otlp) == {(REPO, "drift"): 0, (REPO, "not_readable"): 0}
    assert [line.split(" (")[0] for line in _state_lines(result.stdout)] == [
        f"Drift check of {REPO}: clean"
    ]


def test_a_row_that_is_not_readable_gives_its_own_state(
    cli: Callable[..., Any],
    onboard_github: OnboardHarness,
    config: Callable[..., Any],
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Until the runner image holds `copier`, the rows that read the baseline are `not readable`:
    the check reports that as its own state, neither drift nor clean."""
    _onboarded(onboard_github, onboard_github.state)
    config(service={"repos": [REPO]})
    real_which = shutil.which
    monkeypatch.setattr(
        shutil,
        "which",
        lambda name, *a, **k: None if name == "copier" else real_which(name, *a, **k),
    )

    result = cli("repos", "onboard", "--all", "--plan")

    points = _drift_points(otlp)
    assert result.exit_code == 1, result.output
    assert points[(REPO, "drift")] == 0
    assert points[(REPO, "not_readable")] > 0
    assert [line.split(" (")[0] for line in _state_lines(result.stdout)] == [
        f"Drift check of {REPO}: not readable"
    ]


def _command_statuses(otlp: FakeCollector) -> list[str]:
    points = metric_points(otlp.payloads(OtlpSignal.METRICS), COMMAND_TOTAL.name)
    return [str(labels["status"]) for labels, _val in points]


def test_a_plan_with_a_pending_row_records_the_status_verdict(
    cli: Callable[..., Any], onboard_github: OnboardHarness, otlp: FakeCollector
) -> None:
    """Drift is the answer of the check, not a command error: exit 1 stays, status is `verdict`
    (#10632)."""
    _onboarded(onboard_github, onboard_github.state)
    onboard_github.state.immutable_releases = False

    result = cli("repos", "onboard", REPO, "--plan")

    assert result.exit_code == 1, result.output
    assert _command_statuses(otlp) == ["verdict"]


def test_a_plan_with_a_row_that_is_not_readable_records_the_status_error(
    cli: Callable[..., Any],
    onboard_github: OnboardHarness,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A row that the plan could not read is a failure of the command, not drift (#10632)."""
    _onboarded(onboard_github, onboard_github.state)
    real_which = shutil.which
    monkeypatch.setattr(
        shutil,
        "which",
        lambda name, *a, **k: None if name == "copier" else real_which(name, *a, **k),
    )

    result = cli("repos", "onboard", REPO, "--plan")

    assert result.exit_code == 1, result.output
    assert _command_statuses(otlp) == ["error"]


def test_exit_zero_keeps_the_report_and_exits_0_on_drift(
    cli: Callable[..., Any],
    onboard_github: OnboardHarness,
    config: Callable[..., Any],
    otlp: FakeCollector,
) -> None:
    """The nightly Job passes `--exit-zero`: the gauge reports the drift, not the exit code."""
    _onboarded(onboard_github, onboard_github.state)
    onboard_github.state.immutable_releases = False
    config(service={"repos": [REPO]})

    result = cli("repos", "onboard", "--all", "--plan", "--exit-zero")

    assert result.exit_code == 0, result.output
    assert _drift_points(otlp)[(REPO, "drift")] > 0
    assert [line.split(" (")[0] for line in _state_lines(result.stdout)] == [
        f"Drift check of {REPO}: drift"
    ]


def test_exit_zero_needs_all(cli: Callable[..., Any], onboard_github: OnboardHarness) -> None:
    result = cli("repos", "onboard", REPO, "--plan", "--exit-zero")

    assert result.exit_code == 2, result.output
    assert "--exit-zero" in result.output
    assert onboard_github.api.sent == []


def test_one_repository_sets_no_drift_gauge(
    cli: Callable[..., Any],
    onboard_github: OnboardHarness,
    config: Callable[..., Any],
    otlp: FakeCollector,
) -> None:
    _onboarded(onboard_github, onboard_github.state)
    config(service={"repos": [REPO]})

    result = cli("repos", "onboard", REPO, "--plan")

    assert result.exit_code == 0, result.output
    assert (otlp.points(DRIFT_GAUGE), _state_lines(result.stdout)) == ([], [])


def _act_as_the_app(
    harness: OnboardHarness, app_key: str, monkeypatch: pytest.MonkeyPatch, *, drift: bool
) -> None:
    """Make the process act as the App of the harness, as the nightly Job does, and answer its
    token request. With `drift`, the process sets the variable of the drift check."""
    from devops_cli.config.constants import CONST_GITHUB_APP_PRIVATE_KEY_ENV
    from devops_cli.github.rate_limiter import get_github_rate_limiter
    from devops_cli.github.session import reset_github_session

    monkeypatch.setenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, app_key)
    if drift:
        monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK", "true")
    reset_github_session()
    get_github_rate_limiter().update_quota(
        "core", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    expires_at = (datetime.now(UTC) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    harness.api.route(
        "POST",
        f"{API}{MINT}",
        github_json({"token": "ghs_drift", "expires_at": expires_at}, status=201),
    )


def test_the_drift_check_as_the_app_reads_no_user(
    cli: Callable[..., Any],
    onboard_github: OnboardHarness,
    config: Callable[..., Any],
    onboard_app_key: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The nightly Job acts as the App, and GitHub refuses `GET /user` to an installation token:
    row 0 reads no scopes and the run goes on (#6783)."""
    _onboarded(onboard_github, onboard_github.state)
    config(service={"repos": [REPO]})
    _act_as_the_app(onboard_github, onboard_app_key, monkeypatch, drift=False)

    result = cli("repos", "onboard", "--all", "--plan")

    requests = {f"{request.method} {request.url.path}" for request in onboard_github.api.sent}
    assert result.exit_code == 0, result.output
    assert "GET /user" not in requests
    assert {request.split(" ")[0] for request in requests - {f"POST {MINT}"}} == {"GET"}
    assert "0. Preflight: present (the token reports no OAuth scopes)" in result.stdout


def test_the_drift_check_with_a_write_token_sends_only_gets(
    cli: Callable[..., Any],
    onboard_github: OnboardHarness,
    config: Callable[..., Any],
    onboard_app_key: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The token of the drift check can write the contents and the settings of a repository
    (#6888), and a plan still sends GET requests only, also over a repository off its baseline."""
    state = onboard_github.state
    _onboarded(onboard_github, state)
    state.immutable_releases = False
    state.code_quality = {"state": "not-configured"}
    config(service={"repos": [REPO]})
    _act_as_the_app(onboard_github, onboard_app_key, monkeypatch, drift=True)

    result = cli("repos", "onboard", "--all", "--plan")

    mint = [request for request in onboard_github.api.sent if request.url.path == MINT]
    others = [request for request in onboard_github.api.sent if request.url.path != MINT]
    assert result.exit_code == 1, result.output
    assert "   - immutable_releases: true" in result.stdout
    permissions = json.loads(mint[0].content)["permissions"]
    assert (permissions["contents"], permissions["administration"]) == ("write", "write")
    assert others
    assert {request.method for request in others} == {"GET"}


def test_each_repository_of_a_run_names_its_requests(
    cli: Callable[..., Any],
    onboard_github: OnboardHarness,
    config: Callable[..., Any],
    otlp: FakeCollector,
) -> None:
    """The nightly drift check and the child process of a project review send most of their
    requests here, so each request names the repository and the row `onboard` (#11663)."""
    other = RepositoryState(OTHER)
    onboard_github.api.serve(other.answer)
    _onboarded(onboard_github, onboard_github.state)
    _onboarded(onboard_github, other)
    config(service={"repos": [REPO, OTHER], "webhook_url": WEBHOOK_URL})

    cli("repos", "onboard", "--all", "--plan")

    points = otlp.points(GITHUB_REQUESTS_TOTAL.name)
    assert {(labels["repo"], labels["row"]) for labels, _ in points} == {
        (REPO, "onboard"),
        (OTHER, "onboard"),
    }


def test_all_plan_prints_once_only_steps_once_with_count(
    cli: Callable[..., Any], onboard_github: OnboardHarness, config: Callable[..., Any]
) -> None:
    """`devops repos onboard --all --plan` prints once-only steps once after the last report with count (#7305)."""
    other = RepositoryState(OTHER)
    onboard_github.api.serve(other.answer)
    _onboarded(onboard_github, onboard_github.state)
    _onboarded(onboard_github, other)
    for state in (onboard_github.state, other):
        state.environments["release"].secrets.clear()
    del onboard_github.keyring.values["github_release_app_private_key"]
    config(service={"repos": [REPO, OTHER], "webhook_url": WEBHOOK_URL})

    result = cli("repos", "onboard", "--all", "--plan")

    stdout = result.stdout
    after_last_report = stdout.split(f"# Onboarding of {OTHER} at ")[-1]
    assert stdout.count("devops config set github.release_app_private_key --from-file <file>") == 1
    assert (
        "devops config set github.release_app_private_key --from-file <file>" in after_last_report
    )
    assert "2 repositories" in after_last_report
