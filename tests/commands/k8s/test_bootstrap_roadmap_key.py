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


def _write_configmap(product_base: Path, ai: dict[str, Any]) -> Path:
    """Write `configmap.yaml`, the ConfigMap of a Service configuration with the section `ai`,
    into the folder `product_base`, and return that folder."""
    manifest = {
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {"name": "devops-cli-config", "namespace": "devops"},
        "data": {"devops-cli.yaml": yaml.safe_dump({"ai": ai})},
    }
    product_base.mkdir(parents=True, exist_ok=True)
    (product_base / "configmap.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    return product_base


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repository with no file as the current folder. The command finds its product base there
    (`k8s/devops`), and not in the repository of the test run."""
    folder = tmp_path / "checkout"
    (folder / ".git").mkdir(parents=True)
    monkeypatch.chdir(folder)
    return folder


@pytest.fixture
def product_base(checkout: Path) -> Path:
    """The product base of `checkout`, whose Service configuration names `SERVICE_MODELS`."""
    return _write_configmap(
        checkout / "k8s" / "devops",
        _service_ai(intake=LOCAL_MODEL, retitle=LOCAL_MODEL, embedding=EMBEDDING_MODEL),
    )


def _message(result: Any) -> str:
    """The output and the error of `result` on one line, with no line break of the terminal."""
    return " ".join(f"{result.output}{result.exception}".split())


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
    result = runner.invoke(app, ["bootstrap-roadmap-key", "--dry-run"])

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

    result = runner.invoke(app, ["bootstrap-roadmap-key", "--gateway-url", GATEWAY])

    assert result.exit_code == 0
    payload = _generate_requests(web)[0].json
    assert (payload["max_budget"], payload["budget_duration"]) == (50.0, "7d")


def test_default_models_follow_the_service_configuration(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    dns: DnsFake,
    checkout: Path,
) -> None:
    """The list has one source: a model that only the configuration file of this test names is
    in the request."""
    _answer_generate(web, dns, "sk-litellm-roadmap-service-0003")
    _write_configmap(checkout / "k8s" / "devops", _service_ai(refine="example/model-of-this-test"))

    result = runner.invoke(app, ["bootstrap-roadmap-key", "--gateway-url", GATEWAY])

    assert result.exit_code == 0
    assert _generate_requests(web)[0].json["models"] == sorted(
        [CHAT_MODEL, DECISION_MODEL, "example/model-of-this-test"]
    )


def test_default_models_hold_the_code_default_of_a_task_that_the_file_does_not_set(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    dns: DnsFake,
    checkout: Path,
) -> None:
    """The Service uses the code default of a task that its configuration does not set, so the
    key permits that name too."""
    _answer_generate(web, dns, "sk-litellm-roadmap-service-0007")
    _write_configmap(checkout / "k8s" / "devops", {"provider": "gateway", "model": CHAT_MODEL})
    code_default = AITasksConfig().embedding.model

    result = runner.invoke(app, ["bootstrap-roadmap-key", "--gateway-url", GATEWAY])

    assert result.exit_code == 0
    models = _generate_requests(web)[0].json["models"]
    assert code_default not in (None, CHAT_MODEL)
    assert {CHAT_MODEL, code_default} <= set(models)


def test_product_dir_names_another_product_base(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    dns: DnsFake,
    product_base: Path,
    tmp_path: Path,
) -> None:
    _answer_generate(web, dns, "sk-litellm-roadmap-service-0008")
    other = _write_configmap(tmp_path / "other", _service_ai(refine="example/model-of-other"))

    result = runner.invoke(
        app, ["bootstrap-roadmap-key", "--gateway-url", GATEWAY, "--product-dir", str(other)]
    )

    assert result.exit_code == 0
    assert _generate_requests(web)[0].json["models"] == sorted(
        [CHAT_MODEL, DECISION_MODEL, "example/model-of-other"]
    )


def test_models_option_replaces_the_default_list(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    dns: DnsFake,
    checkout: Path,
) -> None:
    """A given list needs no Service configuration: the checkout of this test holds no file."""
    _answer_generate(web, dns, "sk-litellm-roadmap-service-0004")

    result = runner.invoke(
        app,
        [
            "bootstrap-roadmap-key",
            "--gateway-url",
            GATEWAY,
            "--models",
            "example/model-a, example/model-b",
        ],
    )

    assert result.exit_code == 0
    assert _generate_requests(web)[0].json["models"] == ["example/model-a", "example/model-b"]


@pytest.mark.parametrize("value", ["", " , "])
def test_models_option_with_no_name_mints_no_key(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    dns: DnsFake,
    product_base: Path,
    value: str,
) -> None:
    """The gateway reads an empty list as each model, so the command refuses a list with no
    name."""
    _answer_generate(web, dns, "sk-litellm-roadmap-service-0006")

    result = runner.invoke(
        app, ["bootstrap-roadmap-key", "--gateway-url", GATEWAY, "--models", value]
    )

    assert result.exit_code != 0
    assert "--models" in _message(result)
    assert (web.recorded, keyring_store.values, fake_cluster.applied_items()) == ([], {}, [])


_CONFIG = "data:\n  devops-cli.yaml: |\n"


@pytest.mark.parametrize(
    ("content", "cause"),
    [
        pytest.param(None, "FileNotFoundError", id="no-file"),
        pytest.param("kind: ConfigMap\n", "holds no section ai", id="no-data"),
        pytest.param(f"{_CONFIG}    service: {{}}\n", "holds no section ai", id="no-ai-section"),
        pytest.param("data: [\n", "is not valid YAML", id="manifest-not-yaml"),
        pytest.param(f"{_CONFIG}    ai: [\n", "is not valid YAML", id="config-not-yaml"),
        pytest.param(f"{_CONFIG}    ai:\n      model: 7\n", "ai.model:", id="no-name"),
        pytest.param(
            f"{_CONFIG}    ai:\n      key_of_a_later_version: 1\n",
            "ai.key_of_a_later_version:",
            id="unknown-key",
        ),
    ],
)
def test_unreadable_service_configuration_mints_no_key(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    dns: DnsFake,
    checkout: Path,
    content: str | None,
    cause: str,
) -> None:
    """The error names the file and the cause, so that a person does not look in the wrong
    place."""
    _answer_generate(web, dns, "sk-litellm-roadmap-service-0005")
    path = checkout / "k8s" / "devops" / "configmap.yaml"
    if content is not None:
        path.parent.mkdir(parents=True)
        path.write_text(content, encoding="utf-8")

    result = runner.invoke(app, ["bootstrap-roadmap-key", "--gateway-url", GATEWAY])

    assert result.exit_code != 0
    message = _message(result)
    assert "model names of the Service configuration" in message
    assert str(path) in message
    assert cause in message
    assert (web.recorded, keyring_store.values, fake_cluster.applied_items()) == ([], {}, [])


def test_bootstrap_roadmap_key_existing_key_without_force(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    dns: DnsFake,
    checkout: Path,
) -> None:
    """A stored key is pushed as it is, so the command reads no Service configuration: the
    checkout of this test holds no file."""
    keyring_store.values["roadmap_service_llm_key"] = "sk-already-existing-key"

    result = runner.invoke(app, ["bootstrap-roadmap-key", "--gateway-url", GATEWAY])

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

    result = runner.invoke(app, ["bootstrap-roadmap-key", "--force", "--gateway-url", GATEWAY])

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

    result = runner.invoke(app, ["bootstrap-roadmap-key"])

    assert result.exit_code != 0
    assert "Master key not found" in f"{result.output}{result.exception}"
