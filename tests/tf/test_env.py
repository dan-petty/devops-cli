"""Unit tests for the environment of an OpenTofu child (#8208)."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from devops_cli.commands.tf import app
from devops_cli.core.process import build_subprocess_env
from devops_cli.tf.env import tf_child_env
from tests.support.fakes.process import ProcessAnswer, ProcessFake

runner = CliRunner()

KUBE_BACKEND = 'terraform {\n  backend "kubernetes" {\n    secret_suffix = "state"\n  }\n}\n'
LOCAL_BACKEND = 'terraform {\n  backend "local" {}\n}\n'
KUBE_ENV = {"KUBE_CONFIG_PATH": "/k/config", "KUBE_CTX": "lab"}
# The variables that Kubernetes sets in each container of a pod, with an RFC 5737 address.
API_SERVER = {"KUBERNETES_SERVICE_HOST": "192.0.2.1", "KUBERNETES_SERVICE_PORT": "443"}


def _root(base: Path, text: str, *, github: bool = False) -> Path:
    root = base / "tf" / "github" / "dan-petty" if github else base / "stack"
    root.mkdir(parents=True)
    (root / "backend.tf").write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def kubectl(process_fake: ProcessFake) -> ProcessFake:
    process_fake.answer("kubectl", ProcessAnswer(stdout="homelab\n"))
    return process_fake


def test_a_kubernetes_backend_gets_the_kube_settings(tmp_path: Path) -> None:
    root = _root(tmp_path, KUBE_BACKEND)

    assert tf_child_env(root, environ=KUBE_ENV) == KUBE_ENV


def test_another_backend_gets_no_environment(tmp_path: Path) -> None:
    root = _root(tmp_path, LOCAL_BACKEND)

    assert tf_child_env(root, environ={**KUBE_ENV, "GITHUB_TOKEN": "t"}) is None


def test_the_default_kubeconfig_and_current_context_fill_a_placeholder(
    tmp_path: Path, kubectl: ProcessFake
) -> None:
    root = _root(tmp_path, KUBE_BACKEND)

    env = tf_child_env(root, environ={"KUBE_CTX": "<context>", "KUBE_CONFIG_PATH": "..."})

    assert env is not None
    assert env["KUBE_CTX"] == "homelab"
    assert env["KUBE_CONFIG_PATH"] == str(Path.home() / ".kube" / "config")


def test_a_context_that_kubectl_cannot_find_is_left_to_the_backend(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    process_fake.answer("kubectl", ProcessAnswer(returncode=1, stderr="no context"))
    root = _root(tmp_path, KUBE_BACKEND)

    env = tf_child_env(root, environ={"KUBE_CONFIG_PATH": "/k/config"})

    assert env == {"KUBE_CONFIG_PATH": "/k/config"}


def test_a_kubeconfig_variable_is_the_config_of_the_backend(
    tmp_path: Path, kubectl: ProcessFake
) -> None:
    root = _root(tmp_path, KUBE_BACKEND)

    one = tf_child_env(root, environ={"KUBECONFIG": "/k/one"})
    several = tf_child_env(root, environ={"KUBECONFIG": "/k/one:/k/two", "KUBE_CTX": "lab"})

    assert one == {"KUBE_CONFIG_PATH": "/k/one", "KUBE_CTX": "homelab"}
    assert several == {"KUBE_CONFIG_PATHS": "/k/one:/k/two", "KUBE_CTX": "lab"}


def test_several_kubeconfig_files_leave_the_context_probe_to_kubectl(
    tmp_path: Path, kubectl: ProcessFake
) -> None:
    root = _root(tmp_path, KUBE_BACKEND)

    env = tf_child_env(root, environ={"KUBECONFIG": "/k/one:/k/two"})

    assert env == {"KUBE_CONFIG_PATHS": "/k/one:/k/two", "KUBE_CTX": "homelab"}
    probe = next(c for c in kubectl.calls if c.argv[0] == "kubectl")
    assert tuple(probe.argv) == ("kubectl", "config", "current-context")


def test_a_file_that_python_hcl2_cannot_parse_is_left_to_opentofu(tmp_path: Path) -> None:
    root = _root(tmp_path, "this is { not hcl")
    (root / "main.tf").write_text(KUBE_BACKEND, encoding="utf-8")

    assert tf_child_env(root, environ=KUBE_ENV) == KUBE_ENV
    assert tf_child_env(_root(tmp_path / "x", "this is { not hcl"), environ=KUBE_ENV) is None


def test_a_json_configuration_declares_a_backend(tmp_path: Path) -> None:
    root = _root(tmp_path, LOCAL_BACKEND)
    (root / "backend.tf").unlink()
    (root / "backend.tf.json").write_text(
        '{"terraform": {"backend": {"kubernetes": {"secret_suffix": "state"}}}}', encoding="utf-8"
    )

    assert tf_child_env(root, environ=KUBE_ENV) == KUBE_ENV


def test_the_in_cluster_setting_passes_and_no_kube_credential_does(tmp_path: Path) -> None:
    root = _root(tmp_path, KUBE_BACKEND)

    env = tf_child_env(
        root,
        environ={"KUBE_IN_CLUSTER_CONFIG": "true", "KUBE_TOKEN": "t", "KUBE_HOST": "h"},
    )

    assert env == {"KUBE_IN_CLUSTER_CONFIG": "true"}


@pytest.mark.parametrize("in_cluster", ["false", "0", "True"])
def test_no_api_server_variable_passes_when_the_in_cluster_setting_is_off(
    in_cluster: str, tmp_path: Path
) -> None:
    root = _root(tmp_path, KUBE_BACKEND)

    env = tf_child_env(root, environ={"KUBE_IN_CLUSTER_CONFIG": in_cluster, **API_SERVER})

    assert not API_SERVER.keys() & (env or {}).keys()


def test_a_person_passes_the_github_token_to_a_github_root(
    tmp_path: Path, person_caller: None
) -> None:
    root = _root(tmp_path, LOCAL_BACKEND, github=True)

    assert tf_child_env(root, environ={"GITHUB_TOKEN": "t"}) == {"GITHUB_TOKEN": "t"}
    assert tf_child_env(root, environ={"GITHUB_TOKEN": "<token>"}) is None
    assert tf_child_env(root, environ={"GH_TOKEN": "t"}) is None


def test_no_github_token_reaches_a_root_outside_tf_github(
    tmp_path: Path, person_caller: None
) -> None:
    root = _root(tmp_path, KUBE_BACKEND)

    assert tf_child_env(root, environ={**KUBE_ENV, "GITHUB_TOKEN": "t"}) == KUBE_ENV


def test_an_agent_passes_no_ambient_github_token(tmp_path: Path, agent_caller: None) -> None:
    root = _root(tmp_path, KUBE_BACKEND, github=True)

    assert tf_child_env(root, environ={**KUBE_ENV, "GITHUB_TOKEN": "t"}) == KUBE_ENV


def test_the_extra_environment_wins(tmp_path: Path) -> None:
    root = _root(tmp_path, LOCAL_BACKEND, github=True)

    env = tf_child_env(root, environ={"GITHUB_TOKEN": "mine"}, extra={"GITHUB_TOKEN": "reader"})

    assert env == {"GITHUB_TOKEN": "reader"}


# -- the commands -------------------------------------------------------------------------------


@pytest.mark.parametrize("verb", ["init", "plan", "apply", "destroy", "output", "show", "state"])
def test_each_command_that_reads_state_passes_the_kube_settings(
    verb: str, tmp_path: Path, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _root(tmp_path, KUBE_BACKEND)
    process_fake.answer("tofu", ProcessAnswer())
    monkeypatch.setenv("KUBE_CONFIG_PATH", "/k/config")
    monkeypatch.setenv("KUBE_CTX", "lab")
    args = [verb, str(root)] + (["--auto-approve"] if verb in ("apply", "destroy") else [])

    result = runner.invoke(app, args)

    assert result.exit_code == 0, result.output
    call = next(c for c in process_fake.calls if c.argv[0] == "tofu")
    assert call.env == KUBE_ENV


def test_drift_passes_the_kube_settings(
    tmp_path: Path, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _root(tmp_path, KUBE_BACKEND)
    (root / ".terraform").mkdir()
    process_fake.answer("tofu", ProcessAnswer(stdout="{}"))
    monkeypatch.setenv("KUBE_CONFIG_PATH", "/k/config")
    monkeypatch.setenv("KUBE_CTX", "lab")

    runner.invoke(app, ["drift", str(root)])

    calls = [c for c in process_fake.calls if c.argv[0] == "tofu"]
    assert calls
    assert all(c.env == KUBE_ENV for c in calls)


@pytest.mark.parametrize("verb", ["import", "force-unlock", "state", "show"])
def test_each_mirror_verb_passes_the_kube_settings(
    verb: str, tmp_path: Path, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _root(tmp_path, KUBE_BACKEND)
    process_fake.answer("tofu", ProcessAnswer())
    monkeypatch.setenv("KUBE_CONFIG_PATH", "/k/config")
    monkeypatch.setenv("KUBE_CTX", "lab")

    result = runner.invoke(app, [verb, str(root), "x"])

    assert result.exit_code == 0, result.output
    call = next(c for c in process_fake.calls if c.argv[0] == "tofu")
    assert call.env == KUBE_ENV


@pytest.mark.parametrize("verb", ["init", "plan", "apply", "import", "force-unlock"])
@pytest.mark.usefixtures("person_caller")
def test_a_person_passes_the_github_token_to_a_github_root_command(
    verb: str, tmp_path: Path, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _root(tmp_path, LOCAL_BACKEND, github=True)
    process_fake.answer("tofu", ProcessAnswer())
    monkeypatch.setattr("devops_cli.commands.tf._prepare_tf_stack_run", lambda *a, **k: None)
    monkeypatch.setenv("GITHUB_TOKEN", "person-token")
    args = [verb, str(root)] + (["--auto-approve"] if verb == "apply" else [])
    if verb in ("import", "force-unlock"):
        args.append("x")

    result = runner.invoke(app, args)

    assert result.exit_code == 0, result.output
    call = next(c for c in process_fake.calls if c.argv[0] == "tofu")
    assert call.env == {"GITHUB_TOKEN": "person-token"}


@pytest.mark.usefixtures("agent_caller")
def test_an_agent_plan_keeps_the_reader_token_next_to_the_kube_settings(
    tmp_path: Path, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _root(tmp_path, KUBE_BACKEND, github=True)
    process_fake.answer("tofu", ProcessAnswer())
    monkeypatch.setattr(
        "devops_cli.commands.tf._prepare_tf_stack_run",
        lambda *a, **k: {"GITHUB_TOKEN": "reader-token"},
    )
    monkeypatch.setenv("GITHUB_TOKEN", "ambient-token")
    monkeypatch.setenv("KUBE_CONFIG_PATH", "/k/config")
    monkeypatch.setenv("KUBE_CTX", "lab")

    result = runner.invoke(app, ["plan", str(root)])

    assert result.exit_code == 0, result.output
    call = next(c for c in process_fake.calls if c.argv[0] == "tofu")
    assert call.env == {**KUBE_ENV, "GITHUB_TOKEN": "reader-token"}


def test_graph_passes_the_kube_settings_to_each_reader(
    tmp_path: Path, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _root(tmp_path, KUBE_BACKEND)
    (root / ".terraform").mkdir()
    process_fake.answer("tofu", ProcessAnswer(stdout="{}"))
    monkeypatch.setenv("KUBE_CONFIG_PATH", "/k/config")
    monkeypatch.setenv("KUBE_CTX", "lab")

    runner.invoke(app, ["graph", str(root)])
    runner.invoke(app, ["graph", str(root), "--resource", "x.y"])

    calls = [c for c in process_fake.calls if c.argv[0] == "tofu"]
    assert {c.argv[1] for c in calls} == {"graph", "plan", "show"}
    assert all(c.env == KUBE_ENV for c in calls)


def _in_cluster_pod(monkeypatch: pytest.MonkeyPatch) -> None:
    """The environment of a pod that runs `devops tf` with the in-cluster setting, a credential of
    the backend and no kubeconfig."""
    for name in ("KUBECONFIG", "KUBE_CONFIG_PATH", "KUBE_CONFIG_PATHS", "KUBE_CTX"):
        monkeypatch.delenv(name, raising=False)
    for name, value in {
        "KUBE_IN_CLUSTER_CONFIG": "true",
        **API_SERVER,
        "KUBE_TOKEN": "t",
        "KUBE_HOST": "h",
    }.items():
        monkeypatch.setenv(name, value)


def test_the_in_cluster_tofu_child_of_init_gets_the_api_server_and_no_kube_credential(
    tmp_path: Path, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _root(tmp_path, KUBE_BACKEND)
    process_fake.answer("tofu", ProcessAnswer())
    _in_cluster_pod(monkeypatch)

    result = runner.invoke(app, ["init", str(root)])

    assert result.exit_code == 0, result.output
    call = next(c for c in process_fake.calls if c.argv[0] == "tofu")
    child = build_subprocess_env(call.env)
    assert {name: child.get(name) for name in API_SERVER} == API_SERVER
    assert child["KUBE_IN_CLUSTER_CONFIG"] == "true"
    assert "KUBE_TOKEN" not in child
    assert "KUBE_HOST" not in child


def test_the_tofu_child_of_a_root_with_no_kubernetes_backend_gets_no_api_server(
    tmp_path: Path, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _root(tmp_path, LOCAL_BACKEND)
    process_fake.answer("tofu", ProcessAnswer())
    _in_cluster_pod(monkeypatch)

    result = runner.invoke(app, ["init", str(root)])

    assert result.exit_code == 0, result.output
    call = next(c for c in process_fake.calls if c.argv[0] == "tofu")
    assert not API_SERVER.keys() & build_subprocess_env(call.env).keys()
