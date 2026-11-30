"""What `devops k8s audit` runs and tells the user: Polaris in the tool sandbox with the network
profile `kube-api`, and a pass only when Polaris ran and found nothing (#2132).

These cases fake the process edge with `process_fake`, so no sandbox, proxy or Polaris starts. The
fake finds each program that the audit looks for at `/usr/local/bin/<name>`, and bubblewrap at a
stand-in. Polaris answers with its recorded report of a lab cluster
(`tests/fixtures/scanner_runs/runs_with_findings.json`).
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import CONST_KUBE_API_HOST_SCRIPT
from devops_cli.lang import MESSAGES
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.paths import FIXTURES

_UID_MAP_REFUSED = "bwrap: setting up uid map: Permission denied"


def _recorded_report() -> dict[str, Any]:
    """The recorded report of Polaris, with failed checks of three resources."""
    runs = json.loads((FIXTURES / "scanner_runs" / "runs_with_findings.json").read_text("utf-8"))
    report: dict[str, Any] = json.loads(runs["polaris"]["stdout"])
    return report


def _clean_report() -> dict[str, Any]:
    """The recorded report of Polaris with no resource that failed a check."""
    return {**_recorded_report(), "Results": []}


def _config_view(call: ProcessCall) -> subprocess.CompletedProcess[str]:
    """What `kubectl config view --minify --output=json` prints: the current context `example`,
    with the namespace `apps` and the credentials redacted."""
    view = {
        "current-context": "example",
        "contexts": [
            {
                "name": "example",
                "context": {"cluster": "example", "user": "example", "namespace": "apps"},
            }
        ],
        "users": [{"name": "example", "user": {"token": "REDACTED"}}],
    }
    return subprocess.CompletedProcess(list(call.argv), 0, json.dumps(view), "")


def _is_kube_api_run(call: ProcessCall) -> bool:
    """Whether `call` is the run of Polaris through the relay to the API server."""
    return CONST_KUBE_API_HOST_SCRIPT in call.argv


@pytest.fixture
def cluster(
    process_fake: ProcessFake, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> ProcessFake:
    """A host that can start the sandbox, with a kubeconfig of the context `example`. Polaris
    answers with its recorded report."""
    bwrap = tmp_path / "bwrap-bin" / "bwrap"
    bwrap.parent.mkdir()
    bwrap.write_text("#!/bin/sh\nexit 99\n", encoding="utf-8")
    bwrap.chmod(0o755)
    monkeypatch.chdir(tmp_path)
    which = shutil.which
    monkeypatch.setattr(
        shutil,
        "which",
        lambda name, *a, **k: str(bwrap) if name == "bwrap" else which(name, *a, **k),
    )
    process_fake.answer(
        lambda call: call.argv[1:3] == ("config", "view"), ProcessAnswer(side_effect=_config_view)
    )
    process_fake.answer(_is_kube_api_run, ProcessAnswer(stdout=json.dumps(_recorded_report())))
    return process_fake


def test_k8s_audit_runs_polaris_in_the_sandbox_with_the_kube_api_profile(
    cli: Any, cluster: ProcessFake
) -> None:
    """The audit starts `kubectl proxy` for the current context outside bubblewrap, and Polaris in
    bubblewrap with no network of its own, over every namespace, from an empty directory that does
    not stay. It shows each finding of Polaris with the ID of its check, and exits 0."""
    result = cli("k8s", "audit", env={"COLUMNS": "400"})

    runs = [call for call in cluster.calls if _is_kube_api_run(call)]
    assert len(runs) == 1
    argv, cwd = runs[0].argv, runs[0].cwd
    bwrap = argv.index(shutil.which("bwrap"))
    assert (
        argv[7],
        "--unshare-all" in argv[bwrap:],
        "--share-net" in argv,
        argv[-7:],
        argv[argv.index("--chdir") + 1] == str(cwd),
        cwd is not None and cwd.exists(),
        "[deploymentMissingReplicas]" in result.output,
        result.exit_code,
    ) == (
        "example",
        True,
        False,
        (
            shutil.which("polaris"),
            "audit",
            "--format",
            "json",
            "--only-show-failed-tests",
            "--log-level",
            "error",
        ),
        True,
        False,
        True,
        0,
    )


def test_k8s_audit_passes_only_when_polaris_ran_and_found_nothing(
    cli: Any, cluster: ProcessFake
) -> None:
    """Polaris ran and its report has no failed check, so the audit reports the pass and exits 0."""
    cluster.answer(_is_kube_api_run, ProcessAnswer(stdout=json.dumps(_clean_report())))

    result = cli("k8s", "audit")

    runs = [call for call in cluster.calls if _is_kube_api_run(call)]
    assert (len(runs), MESSAGES.k8s.polaris_passed in result.output, result.exit_code) == (
        1,
        True,
        0,
    )


def test_k8s_audit_fails_when_polaris_did_not_run(cli: Any, cluster: ProcessFake) -> None:
    """On a host whose kernel refuses bubblewrap a user namespace, Polaris does not run. The audit
    says so with the status and the cause, reports no pass, and exits 1."""
    cluster.answer(
        lambda call: call.argv[0] == shutil.which("bwrap"),
        ProcessAnswer(returncode=1, stderr=f"{_UID_MAP_REFUSED}\n"),
    )

    result = cli("k8s", "audit")

    not_run = MESSAGES.k8s.polaris_not_run.format(
        status="coverage_gap",
        reason=f"bubblewrap cannot make a sandbox on this host: {_UID_MAP_REFUSED}",
    )
    assert (
        " ".join(not_run.split()) in " ".join(result.output.split()),
        MESSAGES.k8s.polaris_passed in result.output,
        [call for call in cluster.calls if _is_kube_api_run(call)],
        result.exit_code,
    ) == (True, False, [], 1)


def test_k8s_audit_fails_when_polaris_cannot_read_the_cluster(
    cli: Any, cluster: ProcessFake
) -> None:
    """Polaris writes no report and exits 1 when a read of the cluster fails, such as a list that
    RBAC forbids. The audit reports no pass and exits 1."""
    cluster.answer(
        _is_kube_api_run, ProcessAnswer(returncode=1, stderr="nodes is forbidden: example\n")
    )

    result = cli("k8s", "audit")

    assert (MESSAGES.k8s.polaris_passed in result.output, result.exit_code) == (False, 1)


def _repository_with_a_tree(root: Path) -> tuple[Path, Path]:
    """A repository at `root` with an empty environment tree `k8s`, and the path of its Polaris
    config file, which does not exist yet."""
    (root / ".git").mkdir(parents=True)
    (root / "k8s").mkdir()
    return root / "k8s", root / ".polaris.yaml"


@pytest.mark.parametrize("named_by", ["--k8s-dir", "the project profile"])
def test_k8s_audit_gives_polaris_the_config_of_the_environment_repository(
    cli: Any,
    cluster: ProcessFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    named_by: str,
) -> None:
    """The repository that holds the environment tree has `.polaris.yaml`: Polaris reads it merged
    with its defaults, from a read-only bind, and the audit names the file (#7891)."""
    tree, config = _repository_with_a_tree(tmp_path / "repo")
    config.write_text("checks:\n  pullPolicyNotAlways: ignore\n", encoding="utf-8")
    arguments: tuple[str, ...] = ("--k8s-dir", str(tree))
    if named_by == "the project profile":
        profile = tree.parent / ".devops" / "project.toml"
        profile.parent.mkdir()
        profile.write_text('[kubernetes]\ndir = "k8s"\n', encoding="utf-8")
        monkeypatch.chdir(tree.parent)
        arguments = ()

    result = cli("k8s", "audit", *arguments, env={"COLUMNS": "400"})

    (run,) = [call for call in cluster.calls if _is_kube_api_run(call)]
    bind = ("--ro-bind", str(config), str(config))
    assert (
        run.argv[-3:],
        bind in zip(run.argv, run.argv[1:], run.argv[2:], strict=False),
        MESSAGES.k8s.polaris_config.format(path=config) in " ".join(result.output.split()),
        result.exit_code,
    ) == (("--config", str(config), "--merge-config"), True, True, 0)


@pytest.mark.parametrize("environment", ["a tree with no config file", "no environment tree"])
def test_k8s_audit_runs_the_polaris_defaults_without_a_config_file(
    cli: Any, cluster: ProcessFake, tmp_path: Path, environment: str
) -> None:
    """With no `.polaris.yaml`, or no environment tree at all, Polaris runs its own defaults."""
    arguments: tuple[str, ...] = ()
    if environment == "a tree with no config file":
        tree, _config = _repository_with_a_tree(tmp_path / "repo")
        arguments = ("--k8s-dir", str(tree))

    result = cli("k8s", "audit", *arguments)

    (run,) = [call for call in cluster.calls if _is_kube_api_run(call)]
    assert ("--config" in run.argv, "--merge-config" in run.argv, result.exit_code) == (
        False,
        False,
        0,
    )


def test_k8s_audit_dry_run_names_the_config_file(cli: Any, tmp_path: Path) -> None:
    """The dry run plans the command that the audit runs, with the config file."""
    tree, config = _repository_with_a_tree(tmp_path / "repo")
    config.write_text("checks: {}\n", encoding="utf-8")

    result = cli("k8s", "audit", "--k8s-dir", str(tree), "--dry-run", env={"COLUMNS": "400"})

    assert ("--merge-config" in result.output, result.exit_code) == (True, 0)
