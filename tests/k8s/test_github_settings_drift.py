"""Tests for nightly GitHub settings drift checks and Service App drift tokens (#5328)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from typer.testing import CliRunner

from devops_cli.commands.config import app as config_app
from devops_cli.commands.tf import app as tf_app
from devops_cli.config.constants import (
    CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_PRIVATE_KEY_ENV,
)
from devops_cli.config.settings import load_settings
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.paths import REPO_ROOT

runner = CliRunner()

_KUBE_BACKEND = 'terraform {\n  backend "kubernetes" {\n    secret_suffix = "state"\n  }\n}\n'


def _generate_pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("utf-8")


def _github_stack_root(tmp_path: Path) -> Path:
    root = tmp_path / "tf" / "github" / "dan-petty"
    root.mkdir(parents=True)
    (root / ".terraform").mkdir()
    (root / "backend.tf").write_text(_KUBE_BACKEND, encoding="utf-8")
    return root


def test_tf_stack_config_accepts_optional_repo_and_loads_entries_without_repo(
    config: Any,
) -> None:
    """`tf.stacks` entries accept optional `repo`, keep omitted `repo` valid, and emit JSON."""
    config(
        tf={
            "stacks": [
                {"path": "tf/github/dan-petty", "repo": "dan-petty/infra"},
                {"path": "tf/examples/aws"},
            ]
        }
    )

    stacks = load_settings().tf.stacks
    assert len(stacks) == 2
    assert stacks[0].repo == "dan-petty/infra"
    assert stacks[1].repo is None

    res = runner.invoke(config_app, ["get", "tf.stacks", "--json"])
    assert res.exit_code == 0, res.output
    parsed = json.loads(res.stdout)
    assert isinstance(parsed, list)
    assert parsed[0]["path"] == "tf/github/dan-petty"
    assert parsed[0]["repo"] == "dan-petty/infra"
    assert parsed[1]["repo"] is None


@pytest.mark.usefixtures("agent_caller")
def test_drift_check_token_asks_only_drift_permissions_and_reaches_tofu(
    tmp_path: Path,
    config: Any,
    keyring_store: FakeKeyring,
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When `service.github_app.drift_check` is true, `tofu` receives the scoped Service App token."""
    root = _github_stack_root(tmp_path)
    pem = _generate_pem()
    keyring_store.values["tf_github_reader_private_key"] = "reader-should-not-be-read"
    monkeypatch.setenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, pem)
    monkeypatch.setenv("KUBE_IN_CLUSTER_CONFIG", "true")
    monkeypatch.setenv("GITHUB_TOKEN", "ambient-should-not-leak")

    config(
        tf={
            "stacks": [{"path": "tf/github/dan-petty", "repo": "dan-petty/infra"}],
        },
        service={
            "github_app": {
                "app_id": 1001,
                "installation_ids": {"dan-petty": 42},
                "slug": "devops-cli-service",
                "drift_check": True,
            }
        },
    )

    github_api.route(
        "POST",
        "/app/installations/42/access_tokens",
        github_json(
            {
                "token": "ghs_service_drift_tok",
                "expires_at": "2026-12-08T12:00:00Z",
                "permissions": CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS,
            }
        ),
    )
    process_fake.answer("tofu", ProcessAnswer(stdout="{}"))

    drift_res = runner.invoke(tf_app, ["drift", str(root)])
    assert drift_res.exit_code == 0, drift_res.output

    plan_res = runner.invoke(tf_app, ["plan", str(root), "-detailed-exitcode", "-lock=false"])
    assert plan_res.exit_code == 0, plan_res.output

    token_calls = [
        req for req in github_api.sent if req.url.path == "/app/installations/42/access_tokens"
    ]
    assert token_calls
    for req in token_calls:
        body = json.loads(req.content or b"{}")
        assert body["permissions"] == CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS

    assert "tf_github_reader_private_key" not in keyring_store.secret_reads()

    tofu_calls = [call for call in process_fake.calls if call.argv[0] == "tofu"]
    assert len(tofu_calls) >= 2
    for call in tofu_calls:
        assert call.env is not None
        assert call.env["GITHUB_TOKEN"] == "ghs_service_drift_tok"
        assert call.env["KUBE_IN_CLUSTER_CONFIG"] == "true"


def test_github_settings_drift_manifests_kustomization_and_base_config() -> None:
    """`github-settings-drift` WorkflowTemplate, CronWorkflow, and kustomization follow #5328."""
    devops_dir = REPO_ROOT / "k8s" / "devops"
    kustomize = yaml.safe_load((devops_dir / "kustomization.yaml").read_text(encoding="utf-8"))
    assert "workflowtemplate-github-settings-drift.yaml" in kustomize["resources"]
    assert "cronworkflow-github-settings-drift.yaml" in kustomize["resources"]

    configmap_raw = yaml.safe_load((devops_dir / "configmap.yaml").read_text(encoding="utf-8"))
    base_cfg = yaml.safe_load(configmap_raw["data"]["devops-cli.yaml"])
    assert not base_cfg.get("tf", {}).get("stacks")

    cron = yaml.safe_load(
        (devops_dir / "cronworkflow-github-settings-drift.yaml").read_text(encoding="utf-8")
    )
    assert cron["kind"] == "CronWorkflow"
    assert cron["metadata"]["name"] == "github-settings-drift"
    assert cron["spec"]["timezone"] == "UTC"
    assert cron["spec"]["concurrencyPolicy"] == "Forbid"
    assert cron["spec"]["workflowSpec"]["workflowTemplateRef"]["name"] == "github-settings-drift"

    wt = yaml.safe_load(
        (devops_dir / "workflowtemplate-github-settings-drift.yaml").read_text(encoding="utf-8")
    )
    assert wt["kind"] == "WorkflowTemplate"
    assert wt["metadata"]["name"] == "github-settings-drift"
    spec = wt["spec"]
    assert spec["serviceAccountName"] == "github-settings-drift"
    assert spec["executor"]["serviceAccountName"] == "argo-executor"
    assert spec["podGC"]["strategy"] == "OnWorkflowSuccess"
    assert spec["ttlStrategy"]
    assert spec["activeDeadlineSeconds"] > 1800

    templates = {tpl["name"]: tpl for tpl in spec["templates"]}
    assert "resolve-stacks" in templates
    assert "plan-stack" in templates

    plan_tpl = templates["plan-stack"]
    plan_container = plan_tpl["container"]
    assert "envFrom" not in plan_container
    env_map = {item["name"]: item for item in plan_container["env"]}
    assert env_map["DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK"]["value"] == "true"
    assert env_map["KUBE_IN_CLUSTER_CONFIG"]["value"] == "true"
    assert env_map["DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY"]["valueFrom"]["secretKeyRef"] == {
        "name": "devops-cli",
        "key": "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY",
    }
    plan_text = "\n".join(plan_container.get("args", []))
    assert "devops tf drift" in plan_text
    assert "devops tf plan" in plan_text
    assert "-detailed-exitcode" in plan_text
    assert "-lock=false" in plan_text
    assert "apply" not in plan_text.lower()


def test_drift_token_keyring_fallback_direct_env_and_error_handling(
    tmp_path: Path,
    config: Any,
    keyring_store: FakeKeyring,
    github_api: GitHubApiFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cover blank `repo`, unmatched `stack_repo`, keyring fallback, direct `tf_child_env`, and 422."""
    from devops_cli.exceptions.tf import TFAccessRefusedError
    from devops_cli.tf.access import drift_github_env, stack_repo
    from devops_cli.tf.env import tf_child_env

    root = _github_stack_root(tmp_path)
    unmatched = _github_stack_root(tmp_path / "other")
    monkeypatch.delenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, raising=False)
    keyring_store.values["service_github_app_private_key"] = _generate_pem()

    config(
        tf={
            "stacks": [
                {"path": "tf/github/someone-else", "repo": "   "},
                {"path": str(root), "repo": "dan-petty/infra"},
            ],
        },
        service={
            "github_app": {
                "app_id": 1001,
                "installation_ids": {"dan-petty": 42},
                "slug": "devops-cli-service",
                "drift_check": True,
            }
        },
    )

    stacks = load_settings().tf.stacks
    assert stacks[0].repo is None
    assert stack_repo(unmatched) is None

    github_api.route(
        "POST",
        "/app/installations/42/access_tokens",
        github_json(
            {
                "token": "ghs_keyring_tok",
                "expires_at": "2026-12-08T12:00:00Z",
                "permissions": CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS,
            }
        ),
    )
    direct = tf_child_env(root, environ={"KUBE_IN_CLUSTER_CONFIG": "true"})
    assert direct == {"KUBE_IN_CLUSTER_CONFIG": "true", "GITHUB_TOKEN": "ghs_keyring_tok"}

    github_api.route(
        "POST",
        "/app/installations/42/access_tokens",
        github_json({"message": "bad permissions"}, status=422),
    )
    with pytest.raises(TFAccessRefusedError) as caught:
        drift_github_env(root)
    assert caught.value.details["key"] == "service.github_app.private_key"


def test_prometheus_rules_and_fixtures_cover_github_settings_drift_alert() -> None:
    """`prometheus-rules-values.yaml` and `argo_workflows_tests.yaml` include #5328 alert cases."""
    rules_text = (
        REPO_ROOT / "k8s" / "devops" / "monitoring" / "prometheus-rules-values.yaml"
    ).read_text(encoding="utf-8")
    assert "GitHubSettingsDriftFailed" in rules_text
    assert 'name="github-settings-drift"' in rules_text

    cases_text = (
        REPO_ROOT / "tests" / "fixtures" / "prometheus_rules" / "argo_workflows_tests.yaml"
    ).read_text(encoding="utf-8")
    assert "GitHubSettingsDriftFailed" in cases_text
    assert 'name="github-settings-drift"' in cases_text


def test_workflowtemplate_github_settings_drift_declares_ref_input() -> None:
    """`github-settings-drift` declares workflow argument `ref` and passes it to `plan-stack` (#9513)."""
    manifest = yaml.safe_load(
        (REPO_ROOT / "k8s" / "devops" / "workflowtemplate-github-settings-drift.yaml").read_text(
            encoding="utf-8"
        )
    )
    wf_params = {p["name"]: p.get("value") for p in manifest["spec"]["arguments"]["parameters"]}
    assert wf_params["ref"] == ""

    templates = {t["name"]: t for t in manifest["spec"]["templates"]}
    plan_step = templates["drift-all"]["steps"][1][0]
    step_params = {p["name"]: p["value"] for p in plan_step["arguments"]["parameters"]}
    assert step_params["ref"] == "{{workflow.parameters.ref}}"

    plan_inputs = [p["name"] for p in templates["plan-stack"]["inputs"]["parameters"]]
    assert "ref" in plan_inputs
    assert "{{inputs.parameters.ref}}" in templates["plan-stack"]["container"]["args"][0]
