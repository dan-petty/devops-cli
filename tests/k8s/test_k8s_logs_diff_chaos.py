"""Unit tests for Kubernetes stream-logs, diff-helm, and chaos commands."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.defaults import DEFAULT_SUBPROCESS_TIMEOUT_SECONDS
from devops_cli.exceptions.k8s import KubernetesLoggingError
from devops_cli.k8s.chaos import execute_chaos_experiment
from devops_cli.k8s.cluster_plans import plan_k8s_stream_logs
from devops_cli.k8s.diff import diff_helm_release
from devops_cli.k8s.logs import (
    _FOLLOW_TIMEOUT_SECONDS,
    stream_logs_argv,
    stream_multi_pod_logs,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.process import ProcessAnswer, ProcessFake


def test_stream_multi_pod_logs_dry_run() -> None:
    rc = stream_multi_pod_logs("test-app", dry_run=True)
    assert rc == 0


def test_stream_multi_pod_logs_stern(process_fake: ProcessFake) -> None:
    process_fake.answer(
        lambda call: "stern" in call.argv[0],
        ProcessAnswer(returncode=0, stdout=""),
    )
    rc = stream_multi_pod_logs("test-app", namespace="prod", follow=False)
    assert rc == 0
    assert len(process_fake.calls) > 0


def test_stream_multi_pod_logs_kubectl_fallback(
    process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _cmd: None)
    process_fake.answer(
        lambda call: "kubectl" in call.argv[0],
        ProcessAnswer(returncode=0, stdout=""),
    )
    rc = stream_multi_pod_logs("test-app", namespace="default", follow=False)
    assert rc == 0
    assert len(process_fake.calls) > 0


def test_stream_multi_pod_logs_captures_no_output(process_fake: ProcessFake) -> None:
    """The tool owns the terminal, so the run captures neither stdout nor stderr."""
    process_fake.answer(lambda _call: True, ProcessAnswer(returncode=0))
    rc = stream_multi_pod_logs("test-app", follow=False)
    assert rc == 0
    call = process_fake.calls[0]
    assert call.capture_output is False
    assert call.timeout == DEFAULT_SUBPROCESS_TIMEOUT_SECONDS


def test_stream_multi_pod_logs_follow_runs_for_one_working_day(process_fake: ProcessFake) -> None:
    """A follow session outlives the 1,800 s default of `run_subprocess`."""
    process_fake.answer(lambda _call: True, ProcessAnswer(returncode=0))
    stream_multi_pod_logs("test-app", follow=True)
    assert _FOLLOW_TIMEOUT_SECONDS == 28800.0
    assert process_fake.calls[0].timeout == _FOLLOW_TIMEOUT_SECONDS


@pytest.mark.parametrize("stern_on_path", [True, False])
def test_stream_logs_argv_is_the_argv_of_the_plan_and_of_the_run(
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
    stern_on_path: bool,
) -> None:
    """One builder gives the argument list of the dry-run plan and of the live run."""
    monkeypatch.setattr(
        shutil, "which", lambda _cmd: "/usr/local/bin/stern" if stern_on_path else None
    )
    process_fake.answer(lambda _call: True, ProcessAnswer(returncode=0))

    argv = stream_logs_argv("web", namespace="prod", container="nginx", tail=50, follow=True)
    stream_multi_pod_logs("web", namespace="prod", container="nginx", tail_lines=50, follow=True)
    plan = plan_k8s_stream_logs("web", namespace="prod", container="nginx", tail=50, follow=True)

    assert tuple(argv) == process_fake.calls[0].argv
    assert plan[0].argv == tuple(argv)
    assert plan[0].method == ("stern" if stern_on_path else "kubectl")


def test_stream_multi_pod_logs_names_stern_when_absent(
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The fallback message names the tool that the command could not find."""
    monkeypatch.setattr(shutil, "which", lambda _cmd: None)
    process_fake.answer(lambda _call: True, ProcessAnswer(returncode=0))
    stream_multi_pod_logs("test-app")
    assert process_fake.calls[0].argv[0] == "kubectl"
    assert "Stern not found" in capsys.readouterr().out


def test_stream_multi_pod_logs_follow_limit_is_a_logging_error(process_fake: ProcessFake) -> None:
    """The 8 hour stop is an error of the command, not an uncaught `TimeoutExpired`."""
    process_fake.answer(
        lambda _call: True,
        ProcessAnswer(
            side_effect=subprocess.TimeoutExpired(
                cmd=["stern", "test-app"], timeout=_FOLLOW_TIMEOUT_SECONDS
            )
        ),
    )
    with pytest.raises(KubernetesLoggingError) as raised:
        stream_multi_pod_logs("test-app", follow=True)
    assert "28800" in str(raised.value)


def test_stream_logs_cli_reports_the_follow_limit(
    process_fake: ProcessFake, cli: Callable[..., Any]
) -> None:
    """The wrapper prints the message of the logging error and exits 1."""
    process_fake.answer(
        lambda _call: True,
        ProcessAnswer(
            side_effect=subprocess.TimeoutExpired(
                cmd=["stern", "test-app"], timeout=_FOLLOW_TIMEOUT_SECONDS
            )
        ),
    )
    result = cli("k8s", "stream-logs", "test-app", "--follow")
    assert result.exit_code == 1
    assert "28800" in result.output


def test_diff_helm_release_dry_run(tmp_path: Path) -> None:
    chart = tmp_path / "mychart"
    chart.mkdir()
    rc, output = diff_helm_release("my-rel", chart, dry_run=True)
    assert rc == 0
    assert "Deployment" in output


def test_diff_helm_release_live(process_fake: ProcessFake, tmp_path: Path) -> None:
    process_fake.answer(
        lambda call: "helm" in call.argv[0],
        ProcessAnswer(returncode=0, stdout="No changes"),
    )
    chart = tmp_path / "mychart"
    chart.mkdir()
    rc, output = diff_helm_release("my-rel", chart)
    assert rc == 0
    assert output == "No changes"


def test_execute_chaos_experiment_dry_run() -> None:
    result = execute_chaos_experiment("pod-kill", "web-app", dry_run=True)
    assert result.recovered_successfully is True
    assert result.pods_affected == 1


def test_execute_chaos_experiment_live(process_fake: ProcessFake, clock: ClockFake) -> None:
    process_fake.answer(
        lambda call: "get" in call.argv,
        ProcessAnswer(returncode=0, stdout="pod/web-app-123\n"),
    )
    process_fake.answer(
        lambda call: "delete" in call.argv,
        ProcessAnswer(returncode=0, stdout=""),
    )
    process_fake.answer(
        lambda call: "rollout" in call.argv,
        ProcessAnswer(returncode=0, stdout="deployment successfully rolled out\n"),
    )
    result = execute_chaos_experiment("pod-kill", "web-app", duration_seconds=1)
    assert result.recovered_successfully is True
    assert result.pods_affected == 1


def _answer_chaos_delete_failure(process_fake: ProcessFake) -> None:
    """Answer get with one pod, the delete with a refusal and the rollout with a healthy one."""
    process_fake.answer(
        lambda call: "get" in call.argv,
        ProcessAnswer(returncode=0, stdout="pod/web-app-123\n"),
    )
    process_fake.answer(
        lambda call: "delete" in call.argv,
        ProcessAnswer(
            returncode=1,
            stderr=(
                'Error from server (Forbidden): admission webhook "example.com" denied the '
                "request: [deny-delete] pod is protected\n"
            ),
        ),
    )
    process_fake.answer(
        lambda call: "rollout" in call.argv,
        ProcessAnswer(returncode=0, stdout="deployment successfully rolled out\n"),
    )


def test_execute_chaos_experiment_reports_zero_pods_when_delete_fails(
    process_fake: ProcessFake, clock: ClockFake
) -> None:
    """A delete that fails stops the experiment before the rollout wait."""
    _answer_chaos_delete_failure(process_fake)

    result = execute_chaos_experiment("pod-kill", "web-app", duration_seconds=1)

    assert result.pods_affected == 0
    assert result.recovered_successfully is False
    assert result.details["error"] == "pod_delete_failed"
    assert all("rollout" not in call.argv for call in process_fake.calls)


def test_cli_k8s_chaos_delete_failure_exits_1_and_reports_zero_pods(
    cli: Callable[..., Any], process_fake: ProcessFake, clock: ClockFake
) -> None:
    """The chaos command reports the delete failure, 0 affected pods and exit code 1."""
    _answer_chaos_delete_failure(process_fake)

    res = cli("k8s", "chaos", "pod-kill", "--deployment", "web-app", "--duration", "1")

    assert res.exit_code == 1
    assert "[deny-delete]" in res.output
    assert "0 pods affected" in res.output
    assert "Resilience experiment passed" not in res.output
    assert all("rollout" not in call.argv for call in process_fake.calls)


def test_cli_k8s_chaos_delete_failure_json_exits_1(
    cli: Callable[..., Any], process_fake: ProcessFake, clock: ClockFake
) -> None:
    """The JSON output carries 0 affected pods and exit code 1."""
    _answer_chaos_delete_failure(process_fake)

    res = cli(
        "k8s", "chaos", "pod-kill", "--deployment", "web-app", "--duration", "1", "--format", "json"
    )

    payload = json.loads(res.output[res.output.index("{") :])
    assert res.exit_code == 1
    assert payload["pods_affected"] == 0
    assert payload["recovered_successfully"] is False


def test_cli_k8s_subcommands_dry_run(cli: Callable[..., Any]) -> None:
    res_logs = cli("k8s", "stream-logs", "test-app", "--dry-run")
    assert res_logs.exit_code == 0

    res_diff = cli("k8s", "diff-helm", "my-release", "--dry-run")
    assert res_diff.exit_code == 0

    res_chaos = cli("k8s", "chaos", "pod-kill", "--dry-run")
    assert res_chaos.exit_code == 0

    res_pods = cli("k8s", "pods", "--dry-run", "-n", "kube-system")
    assert res_pods.exit_code == 0
    assert "list_namespaced_pod" in res_pods.output


def test_execute_chaos_experiment_rejects_injection_arguments() -> None:
    from devops_cli.exceptions import ValidationError

    with pytest.raises(ValidationError, match="Invalid Kubernetes namespace identifier"):
        execute_chaos_experiment("pod-kill", "web-app", namespace="--all-namespaces")

    with pytest.raises(ValidationError, match="Invalid Kubernetes deployment identifier"):
        execute_chaos_experiment("pod-kill", "web-app; rm -rf", namespace="default")


def test_execute_chaos_experiment_rejects_invalid_target_pod(process_fake: ProcessFake) -> None:
    from devops_cli.exceptions import ValidationError

    process_fake.answer(
        lambda call: "get" in call.argv,
        ProcessAnswer(returncode=0, stdout="pod/--flag-injection\n"),
    )
    with pytest.raises(ValidationError, match="Invalid Kubernetes pod identifier"):
        execute_chaos_experiment("pod-kill", "web-app", duration_seconds=1)
