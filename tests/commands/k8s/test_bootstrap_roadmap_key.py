"""Unit tests for `devops k8s bootstrap-roadmap-key`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from devops_cli.commands.k8s import app
from devops_cli.config.settings import AITasksConfig
from tests.support.cluster_secret_fakes import FakeCluster
from tests.support.fakes.dns import DnsFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.process import ProcessAnswer, ProcessFake

runner = CliRunner()

GATEWAY = "https://ai.example.com"
GENERATE_URL = f"{GATEWAY}/key/generate"
CHAT_MODEL = "openrouter/deepseek/deepseek-v4.1-flash-1017"
LOCAL_MODEL = "local/qwen3.8:27b"
EMBEDDING_MODEL = "local/qwen3-embedding:0.6b"
DECISION_MODEL = "typesafe/jev-1.14"
SERVICE_MODELS = sorted([CHAT_MODEL, LOCAL_MODEL, EMBEDDING_MODEL, DECISION_MODEL])


def _service_ai(**task_models: str) -> dict[str, Any]:
    """The section `ai` of a Service configuration that sets the model of each task, so that no
    code default of a task is in the list: `CHAT_MODEL`, or the model that `task_models` gives."""
    tasks = {task: {"model": CHAT_MODEL} for task in AITasksConfig.model_fields}
    tasks.update({task: {"model": model} for task, model in task_models.items()})
    return {
        "provider": "gateway",
        "model": CHAT_MODEL,
        "decision_model": DECISION_MODEL,
        "tasks": tasks,
    }


def _product_base(folder: Path, ai: dict[str, Any]) -> Path:
    """Write `configmap.yaml`, the ConfigMap of a Service configuration with the section `ai`,
    into `folder`, and return `folder` as the product base."""
    manifest = {
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {"name": "devops-cli-config", "namespace": "devops"},
        "data": {"devops-cli.yaml": yaml.safe_dump({"ai": ai})},
    }
    (folder / "configmap.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    return folder


@pytest.fixture
def product_base(tmp_path: Path) -> Path:
    """A product base whose Service configuration names `SERVICE_MODELS`."""
    return _product_base(
        tmp_path,
        _service_ai(intake=LOCAL_MODEL, retitle=LOCAL_MODEL, embedding=EMBEDDING_MODEL),
    )


@pytest.fixture
def fake_cluster(process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch) -> FakeCluster:
    monkeypatch.setenv("DEVOPS_CLI_TELEMETRY_ENABLED", "false")
    monkeypatch.setenv("K8S_CONTEXT", "test-ctx")
    cluster = FakeCluster()
    cluster.add_secret("llm", "llm-gateway-secrets", {"master-key": "sk-master-key-0001"})
    process_fake.answer(lambda _call: True, ProcessAnswer(side_effect=cluster))
    return cluster


def _answer_generate(web: WebFake, dns: DnsFake, key: str) -> None:
    """Let the gateway of the test answer `/key/generate` with `key`."""
    dns.add("ai.example.com", "127.0.0.1")
    web.answer(GENERATE_URL, 200, method="POST", body=json.dumps({"key": key}).encode())


def _generate_requests(web: WebFake) -> list[Any]:
    return [request for request in web.recorded if request.url == GENERATE_URL]


def test_bootstrap_roadmap_key_dry_run(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    product_base: Path,
) -> None:
    result = runner.invoke(
        app, ["bootstrap-roadmap-key", "--dry-run", "--product-dir", str(product_base)]
    )

    assert result.exit_code == 0
    details = json.loads(result.output[result.output.index("{") :])["details"]
    assert (details["models"], details["budget"], details["budget_duration"]) == (
        SERVICE_MODELS,
        50.0,
        "7d",
    )
    assert (web.recorded, keyring_store.values, fake_cluster.applied_items()) == ([], {}, [])


def test_bootstrap_roadmap_key_mints_and_pushes(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    dns: DnsFake,
    product_base: Path,
) -> None:
    _answer_generate(web, dns, "sk-litellm-roadmap-service-0001")

    result = runner.invoke(
        app,
        [
            "bootstrap-roadmap-key",
            "--gateway-url",
            GATEWAY,
            "--budget",
            "25.0",
            "--budget-duration",
            "30d",
            "--rpm",
            "30",
            "--product-dir",
            str(product_base),
        ],
    )

    assert result.exit_code == 0
    assert keyring_store.values.get("roadmap_service_llm_key") == "sk-litellm-roadmap-service-0001"

    # Verify request payload sent to the gateway
    requests = _generate_requests(web)
    assert len(requests) == 1
    assert requests[0].headers.get("authorization") == "Bearer sk-master-key-0001"
    assert requests[0].json == {
        "key_alias": "roadmap-service",
        "max_budget": 25.0,
        "budget_duration": "30d",
        "rpm_limit": 30,
        "models": SERVICE_MODELS,
    }

    # Verify secret applied to the cluster
    applied = fake_cluster.applied_items()
    roadmap_secrets = [
        item
        for item in applied
        if item.get("metadata", {}).get("name") == "roadmap-service-llm-key"
    ]
    assert len(roadmap_secrets) == 1


def test_default_budget_has_a_reset_period(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    dns: DnsFake,
    product_base: Path,
) -> None:
    _answer_generate(web, dns, "sk-litellm-roadmap-service-0002")

    result = runner.invoke(
        app,
        ["bootstrap-roadmap-key", "--gateway-url", GATEWAY, "--product-dir", str(product_base)],
    )

    assert result.exit_code == 0
    payload = _generate_requests(web)[0].json
    assert (payload["max_budget"], payload["budget_duration"]) == (50.0, "7d")


def test_default_models_follow_the_service_configuration(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    dns: DnsFake,
    tmp_path: Path,
) -> None:
    """The list has one source: a model that only the configuration file of this test names is
    in the request."""
    _answer_generate(web, dns, "sk-litellm-roadmap-service-0003")
    product_base = _product_base(tmp_path, _service_ai(refine="example/model-of-this-test"))

    result = runner.invoke(
        app,
        ["bootstrap-roadmap-key", "--gateway-url", GATEWAY, "--product-dir", str(product_base)],
    )

    assert result.exit_code == 0
    assert _generate_requests(web)[0].json["models"] == sorted(
        [CHAT_MODEL, DECISION_MODEL, "example/model-of-this-test"]
    )


def test_models_option_replaces_the_default_list(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    dns: DnsFake,
    tmp_path: Path,
) -> None:
    """A given list needs no Service configuration: the product base of this test is empty."""
    _answer_generate(web, dns, "sk-litellm-roadmap-service-0004")

    result = runner.invoke(
        app,
        [
            "bootstrap-roadmap-key",
            "--gateway-url",
            GATEWAY,
            "--models",
            "example/model-a, example/model-b",
            "--product-dir",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0
    assert _generate_requests(web)[0].json["models"] == ["example/model-a", "example/model-b"]


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(None, id="no-file"),
        pytest.param("kind: ConfigMap\n", id="no-data"),
        pytest.param("data:\n  devops-cli.yaml: |\n    service: {}\n", id="no-ai-section"),
        pytest.param("data:\n  devops-cli.yaml: |\n    ai: [\n", id="not-yaml"),
        pytest.param("data:\n  devops-cli.yaml: |\n    ai:\n      model: 7\n", id="no-name"),
    ],
)
def test_unreadable_service_configuration_mints_no_key(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    dns: DnsFake,
    tmp_path: Path,
    content: str | None,
) -> None:
    _answer_generate(web, dns, "sk-litellm-roadmap-service-0005")
    if content is not None:
        (tmp_path / "configmap.yaml").write_text(content, encoding="utf-8")

    result = runner.invoke(
        app,
        ["bootstrap-roadmap-key", "--gateway-url", GATEWAY, "--product-dir", str(tmp_path)],
    )

    assert result.exit_code != 0
    message = f"{result.output}{result.exception}"
    assert "model names of the Service configuration" in message
    assert str(tmp_path / "configmap.yaml") in message.replace("\n", "")
    assert (web.recorded, keyring_store.values, fake_cluster.applied_items()) == ([], {}, [])


def test_bootstrap_roadmap_key_existing_key_without_force(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    dns: DnsFake,
    tmp_path: Path,
) -> None:
    """A stored key is pushed as it is, so the command reads no Service configuration: the
    product base of this test is empty."""
    keyring_store.values["roadmap_service_llm_key"] = "sk-already-existing-key"

    result = runner.invoke(
        app,
        ["bootstrap-roadmap-key", "--gateway-url", GATEWAY, "--product-dir", str(tmp_path)],
    )

    assert result.exit_code == 0
    # No HTTP call was made to mint a new key
    assert not any(r.url == GENERATE_URL for r in web.recorded)
    # The existing key was preserved
    assert keyring_store.values["roadmap_service_llm_key"] == "sk-already-existing-key"


def test_bootstrap_roadmap_key_force_regenerates(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    dns: DnsFake,
    product_base: Path,
) -> None:
    keyring_store.values["roadmap_service_llm_key"] = "sk-old-key"
    _answer_generate(web, dns, "sk-new-forced-key")

    result = runner.invoke(
        app,
        [
            "bootstrap-roadmap-key",
            "--force",
            "--gateway-url",
            GATEWAY,
            "--product-dir",
            str(product_base),
        ],
    )

    assert result.exit_code == 0
    assert keyring_store.values["roadmap_service_llm_key"] == "sk-new-forced-key"
    assert any(r.url == GENERATE_URL for r in web.recorded)


def test_bootstrap_roadmap_key_missing_master_key_fails(
    process_fake: ProcessFake,
    keyring_store: FakeKeyring,
    monkeypatch: pytest.MonkeyPatch,
    product_base: Path,
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_TELEMETRY_ENABLED", "false")
    monkeypatch.setenv("K8S_CONTEXT", "test-ctx")
    empty_cluster = FakeCluster()
    process_fake.answer(lambda _call: True, ProcessAnswer(side_effect=empty_cluster))

    result = runner.invoke(app, ["bootstrap-roadmap-key", "--product-dir", str(product_base)])

    assert result.exit_code != 0
    assert "Master key not found" in f"{result.output}{result.exception}"
