"""Unit tests for `devops k8s bootstrap-roadmap-key`."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import httpx2
import pytest
import yaml
from typer.testing import CliRunner

from devops_cli.commands.k8s import app, roadmap_key_bootstrap
from devops_cli.config.os_keyring import SecretStorageError
from devops_cli.config.settings import AITasksConfig
from tests.support.cluster_secret_fakes import FakeCluster
from tests.support.fakes.dns import DnsFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.process import ProcessAnswer, ProcessFake

runner = CliRunner()

GATEWAY = "https://ai.example.com"
GENERATE_URL = f"{GATEWAY}/key/generate"
ALIAS = "roadmap-service"
KEYRING_KEY = "roadmap_service_llm_key"
SECRET = ("devops", "roadmap-service-llm-key")
STORED_KEY = "sk-stored-key-of-the-service-0001"
FALLBACK_GROUP = "fallback-group-of-the-gateway"
FIRST_MINT = "sk-minted-by-the-gateway-0001"
SECOND_MINT = "sk-minted-by-the-gateway-0002"
# The writes of a run that the order of a key replacement is about.
WRITES = frozenset(
    {
        "POST /key/generate",
        f"keyring-write {KEYRING_KEY}",
        "kubectl apply --server-side",
        "kubectl rollout restart",
        "kubectl rollout status",
        "POST /key/delete",
        "POST /key/update",
    }
)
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
        _service_ai(intake=LOCAL_MODEL, embedding=EMBEDDING_MODEL),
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


def _answer(status: int, body: object) -> httpx2.Response:
    return httpx2.Response(status, json=body)


class KeyGateway:
    """The key endpoints of the gateway, with the rules of LiteLLM 1.112.1 that the command meets.

    An alias is unique: `/key/generate` and `/key/update` refuse an alias that another key holds
    (HTTP 400). `/key/delete` takes `keys`, or `key_aliases` when `keys` is empty, and answers
    HTTP 404 when it finds no key. `/key/info` with no `key` gives the options of the key in
    the Authorization header, and a deleted or unknown key gets HTTP 401. `/key/generate` gives
    the hash of the new key as `token`. `keys` holds the options of each key that works.
    """

    def __init__(self, events: list[str]) -> None:
        self.keys: dict[str, dict[str, Any]] = {}
        self.deleted: dict[str, dict[str, Any]] = {}
        self.refused: dict[str, int] = {}
        self.events = events
        self.minted = 0

    def hold(self, key: str, *, alias: str | None = ALIAS, models: Sequence[str] = ()) -> None:
        """Let the gateway hold `key` with `alias` and `models`."""
        self.keys[key] = {"key_alias": alias, "models": list(models)}

    def holders(self, alias: str) -> list[str]:
        """Each key that holds `alias`."""
        return [key for key, options in self.keys.items() if options["key_alias"] == alias]

    def __call__(self, request: httpx2.Request) -> httpx2.Response | None:
        path = request.url.path
        if request.url.host != "ai.example.com" or not path.startswith("/key/"):
            return None
        self.events.append(f"{request.method} {path}")
        if path in self.refused:
            return _answer(self.refused[path], {"error": {"message": "refused by the test"}})
        if path == "/key/info":
            assert "key" not in request.url.params, "the key of the Service stays out of the URL"
            return self._info(request.headers["authorization"].removeprefix("Bearer "))
        body = json.loads(request.content)
        if path == "/key/generate":
            return self._generate(body)
        if path == "/key/update":
            return self._update(body)
        return self._delete(body) if path == "/key/delete" else None

    def _info(self, caller: str) -> httpx2.Response:
        if caller not in self.keys:
            return _answer(401, {"error": {"message": "Authentication Error", "code": "401"}})
        return _answer(200, {"key": f"hash-of-{caller}", "info": self.keys[caller]})

    def _alias_in_use(self, alias: str | None, key: str | None = None) -> httpx2.Response | None:
        if alias is None or self.holders(alias) in ([], [key]):
            return None
        message = (
            f"Key with alias '{alias}' already exists. "
            "Unique key aliases across all keys are required."
        )
        return _answer(400, {"error": {"message": message, "param": "key_alias", "code": "400"}})

    def _generate(self, body: dict[str, Any]) -> httpx2.Response:
        if (refusal := self._alias_in_use(body.get("key_alias"))) is not None:
            return refusal
        self.minted += 1
        key = f"sk-minted-by-the-gateway-{self.minted:04d}"
        self.keys[key] = {"key_alias": None, **body}
        return _answer(200, {"key": key, "token": f"hash-{self.minted:04d}"})

    def _update(self, body: dict[str, Any]) -> httpx2.Response:
        key = body.pop("key")
        if key not in self.keys:
            return _answer(404, {"error": {"message": "Key not found.", "code": "404"}})
        if (refusal := self._alias_in_use(body.get("key_alias"), key)) is not None:
            return refusal
        self.keys[key].update(body)
        return _answer(200, {"key": key, **body})

    def _delete(self, body: dict[str, Any]) -> httpx2.Response:
        named = body.get("keys") or [
            key for alias in body.get("key_aliases", []) for key in self.holders(alias)
        ]
        found = [key for key in named if key in self.keys]
        if not found:
            return _answer(404, {"error": {"message": "{'error': 'No keys found'}", "code": "404"}})
        for key in found:
            self.deleted[key] = self.keys.pop(key)
        return _answer(200, {"deleted_keys": found})


@pytest.fixture
def events(fake_cluster: FakeCluster, keyring_store: FakeKeyring) -> list[str]:
    """Each request to the gateway, each kubectl command and each keyring write of a run, in
    their order."""
    log: list[str] = []
    fake_cluster.events = log
    keyring_store.events = log
    return log


@pytest.fixture
def gateway(web: WebFake, dns: DnsFake, events: list[str]) -> KeyGateway:
    """The gateway of the test at `GATEWAY`. It holds no key."""
    dns.add("ai.example.com", "127.0.0.1")
    server = KeyGateway(events)
    web.serve(server)
    return server


def _generate_requests(web: WebFake) -> list[Any]:
    return [request for request in web.recorded if request.url == GENERATE_URL]


def _requests(web: WebFake, path: str) -> list[Any]:
    """The JSON body of each request to `path` of the gateway."""
    return [request.json for request in web.recorded if request.url == f"{GATEWAY}{path}"]


def _run(*options: str) -> Any:
    """Run the command on the gateway of the test."""
    return runner.invoke(app, ["bootstrap-roadmap-key", "--gateway-url", GATEWAY, *options])


def _replace(*options: str) -> Any:
    """Run the command with `--force` on the gateway of the test."""
    return runner.invoke(
        app, ["bootstrap-roadmap-key", "--force", "--gateway-url", GATEWAY, *options]
    )


def _live_key(cluster: FakeCluster) -> str:
    """The key that the live Secret of the Service holds."""
    return cluster.live_data(*SECRET)["api-key"]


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
    assert details["steps"] == [
        "mint a key with no alias",
        "store the key in the keyring",
        "push the Secret",
        "delete the old key",
        "give the new key the alias",
    ]
    assert (web.recorded, keyring_store.values, fake_cluster.applied_items()) == ([], {}, [])


def test_bootstrap_roadmap_key_mints_and_pushes(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    gateway: KeyGateway,
    product_base: Path,
) -> None:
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
    assert keyring_store.values.get("roadmap_service_llm_key") == FIRST_MINT

    # The mint sends the options and no alias: an alias is unique, so the key gets it last.
    requests = _generate_requests(web)
    assert len(requests) == 1
    assert requests[0].headers.get("authorization") == "Bearer sk-master-key-0001"
    assert requests[0].json == {
        "max_budget": 25.0,
        "budget_duration": "30d",
        "rpm_limit": 30,
        "models": SERVICE_MODELS,
    }
    assert _requests(web, "/key/update") == [{"key": FIRST_MINT, "key_alias": ALIAS}]
    assert gateway.holders(ALIAS) == [FIRST_MINT]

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
    gateway: KeyGateway,
    product_base: Path,
) -> None:
    result = runner.invoke(app, ["bootstrap-roadmap-key", "--gateway-url", GATEWAY])

    assert result.exit_code == 0
    payload = _generate_requests(web)[0].json
    assert (payload["max_budget"], payload["budget_duration"]) == (50.0, "7d")


def test_default_models_follow_the_service_configuration(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    gateway: KeyGateway,
    checkout: Path,
) -> None:
    """The list has one source: a model that only the configuration file of this test names is
    in the request."""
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
    gateway: KeyGateway,
    checkout: Path,
) -> None:
    """The Service uses the code default of a task that its configuration does not set, so the
    key permits that name too."""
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
    gateway: KeyGateway,
    product_base: Path,
    tmp_path: Path,
) -> None:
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
    gateway: KeyGateway,
    checkout: Path,
) -> None:
    """A given list needs no Service configuration: the checkout of this test holds no file."""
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
    gateway: KeyGateway,
    product_base: Path,
    value: str,
) -> None:
    """The gateway reads an empty list as each model, so the command refuses a list with no
    name."""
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
    gateway: KeyGateway,
    checkout: Path,
    content: str | None,
    cause: str,
) -> None:
    """The error names the file and the cause, so that a person does not look in the wrong
    place."""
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


@pytest.fixture
def stored_key(fake_cluster: FakeCluster, keyring_store: FakeKeyring) -> str:
    """The keyring and the live Secret hold `STORED_KEY`, and the Deployment of the Service
    exists."""
    keyring_store.values[KEYRING_KEY] = STORED_KEY
    fake_cluster.add_secret(*SECRET, {"api-key": STORED_KEY}, manager="devops-cli")
    fake_cluster.workloads.add(("devops", "deployment/roadmap-service"))
    return STORED_KEY


def test_a_stored_key_gets_the_new_model_names_of_the_service_configuration(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    events: list[str],
    gateway: KeyGateway,
    stored_key: str,
    product_base: Path,
) -> None:
    """The key holds a copy of the model list from its mint, so a model that the Service
    configuration names later needs an update. The key value stays, so no workload restarts. The
    owner adds the fallback group of the gateway by hand, so the command removes no name."""
    gateway.hold(stored_key, models=[CHAT_MODEL, FALLBACK_GROUP])

    result = _run()

    added = [name for name in SERVICE_MODELS if name != CHAT_MODEL]
    assert result.exit_code == 0
    assert _requests(web, "/key/update") == [
        {"key": stored_key, "models": [CHAT_MODEL, FALLBACK_GROUP, *added]}
    ]
    assert [event for event in events if event in WRITES] == [
        "POST /key/update",
        "kubectl apply --server-side",
    ]
    assert (keyring_store.values[KEYRING_KEY], _live_key(fake_cluster), list(gateway.keys)) == (
        stored_key,
        stored_key,
        [stored_key],
    )
    # The command names the key by its hash, so no URL holds the key value.
    assert [request.url for request in web.recorded if stored_key in request.url] == []


def test_models_option_names_the_models_for_a_stored_key(
    web: WebFake, gateway: KeyGateway, stored_key: str, checkout: Path
) -> None:
    """A given list needs no Service configuration: the checkout of this test holds no file."""
    gateway.hold(stored_key, models=[CHAT_MODEL])

    result = _run("--models", f"{CHAT_MODEL}, {FALLBACK_GROUP}")

    assert (result.exit_code, _requests(web, "/key/update")) == (
        0,
        [{"key": stored_key, "models": [CHAT_MODEL, FALLBACK_GROUP]}],
    )


@pytest.mark.parametrize(
    "held",
    [
        pytest.param([FALLBACK_GROUP, *SERVICE_MODELS], id="holds-each-name"),
        pytest.param([], id="permits-each-model"),
    ],
)
def test_a_stored_key_that_permits_each_name_gets_no_update(
    web: WebFake, gateway: KeyGateway, stored_key: str, product_base: Path, held: list[str]
) -> None:
    """The gateway reads an empty list as each model, so a list of names would remove that."""
    gateway.hold(stored_key, models=held)

    result = _run()

    assert (result.exit_code, _requests(web, "/key/update"), gateway.keys[stored_key]) == (
        0,
        [],
        {"key_alias": ALIAS, "models": held},
    )


@pytest.mark.parametrize("deleted", [False, True], ids=["unknown-key", "deleted-key"])
def test_a_stored_key_that_the_gateway_does_not_hold_stops_the_run(
    fake_cluster: FakeCluster,
    web: WebFake,
    gateway: KeyGateway,
    stored_key: str,
    product_base: Path,
    deleted: bool,
) -> None:
    """Only a new key helps, so the error names the option that mints one."""
    if deleted:
        gateway.deleted[stored_key] = {"key_alias": ALIAS, "models": [CHAT_MODEL]}

    result = _run()

    assert result.exit_code != 0
    assert "bootstrap-roadmap-key --force" in _message(result)
    assert (_requests(web, "/key/update"), fake_cluster.applies()) == ([], [])


def test_a_stored_key_gets_no_request_without_the_model_names(
    web: WebFake, gateway: KeyGateway, stored_key: str, checkout: Path
) -> None:
    """The checkout of this test holds no Service configuration."""
    result = _run()

    assert result.exit_code != 0
    assert "model names of the Service configuration" in _message(result)
    assert web.recorded == []


def test_dry_run_with_a_stored_key_prints_the_names_and_the_steps(
    fake_cluster: FakeCluster, web: WebFake, stored_key: str, product_base: Path
) -> None:
    result = runner.invoke(app, ["bootstrap-roadmap-key", "--dry-run"])

    assert result.exit_code == 0
    details = json.loads(result.output[result.output.index("{") :])["details"]
    assert (details["existing_key"], details["models"], details["steps"]) == (
        True,
        SERVICE_MODELS,
        [
            "read the model names of the stored key",
            "add each model name that the key does not hold",
            "push the Secret",
        ],
    )
    assert (web.recorded, fake_cluster.applies()) == ([], [])


def test_a_stored_key_that_differs_from_the_live_secret_names_commands_that_exist(
    fake_cluster: FakeCluster, gateway: KeyGateway, stored_key: str, product_base: Path
) -> None:
    """The command has no option `--rotate`, so its message names the two commands that
    replace the live value."""
    gateway.hold(stored_key, models=SERVICE_MODELS)
    fake_cluster.add_secret(
        *SECRET, {"api-key": "sk-key-of-another-run-0001"}, manager="devops-cli"
    )

    result = _run()

    message = _message(result)
    assert result.exit_code != 0
    assert "devops k8s push-secrets --only devops/roadmap-service-llm-key --rotate" in message
    assert "devops k8s bootstrap-roadmap-key --force" in message
    assert ("Rerun with --rotate" in message, fake_cluster.applies()) == (False, [])


@pytest.fixture
def old_key(stored_key: str, gateway: KeyGateway) -> str:
    """The state before a rotation: the stored key holds the alias on the gateway, with a model
    list that permits no model of the Service."""
    gateway.hold(stored_key, models=["devops-*"])
    return stored_key


def test_force_replaces_the_key_that_holds_the_alias(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    gateway: KeyGateway,
    old_key: str,
    product_base: Path,
) -> None:
    """The gateway refuses a second key with the alias, so the new key gets the alias last."""
    result = _replace()

    assert (result.exit_code, keyring_store.values[KEYRING_KEY], _live_key(fake_cluster)) == (
        0,
        FIRST_MINT,
        FIRST_MINT,
    )
    assert gateway.keys == {
        FIRST_MINT: {
            "key_alias": ALIAS,
            "models": SERVICE_MODELS,
            "max_budget": 50.0,
            "budget_duration": "7d",
            "rpm_limit": 60,
        }
    }


def test_the_old_key_works_until_the_secret_holds_the_new_key(
    events: list[str], gateway: KeyGateway, old_key: str, product_base: Path
) -> None:
    """The delete requests come after the apply of the Secret, the restart of the Deployment and
    its rollout, so the Secret never holds a key that the gateway deleted."""
    _replace()

    assert [event for event in events if event in WRITES] == [
        "POST /key/generate",
        f"keyring-write {KEYRING_KEY}",
        "kubectl apply --server-side",
        "kubectl rollout restart",
        "kubectl rollout status",
        "POST /key/delete",
        "POST /key/delete",
        "POST /key/update",
    ]


def test_a_failed_rollout_status_stops_the_replacement_before_the_delete(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    gateway: KeyGateway,
    old_key: str,
    product_base: Path,
) -> None:
    """The new pod does not start, so the Service still reads the old key: the run stops before
    it deletes that key and before it gives the alias to a key that no pod reads."""
    fake_cluster.fail_rollout_status = True

    result = _replace()

    message = _message(result)
    assert result.exit_code != 0
    assert "stopped at the step `push the Secret`" in message
    assert "deployment/roadmap-service" in message
    assert (_requests(web, "/key/delete"), _requests(web, "/key/update")) == ([], [])
    assert (keyring_store.values[KEYRING_KEY], gateway.holders(ALIAS)) == (FIRST_MINT, [STORED_KEY])


def test_force_replaces_a_live_secret_that_differs_from_the_keyring(
    fake_cluster: FakeCluster, gateway: KeyGateway, old_key: str, product_base: Path
) -> None:
    """The command has no option `--rotate`, so it must not stop with a hint that names it."""
    fake_cluster.add_secret(
        *SECRET, {"api-key": "sk-key-of-another-run-0001"}, manager="devops-cli"
    )

    result = _replace()

    assert (result.exit_code, _live_key(fake_cluster), "--rotate" in _message(result)) == (
        0,
        FIRST_MINT,
        False,
    )


def test_a_failed_delete_names_the_step_and_the_state(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    gateway: KeyGateway,
    old_key: str,
    product_base: Path,
) -> None:
    gateway.refused["/key/delete"] = 500

    result = _replace()

    message = _message(result)
    assert result.exit_code != 0
    assert "stopped at the step `delete the old key`" in message
    assert "The keyring and the Secret hold the new key" in message
    assert "bootstrap-roadmap-key --force" in message
    assert (_requests(web, "/key/update"), keyring_store.values[KEYRING_KEY]) == ([], FIRST_MINT)
    assert (_live_key(fake_cluster), sorted(gateway.keys)) == (
        FIRST_MINT,
        sorted([FIRST_MINT, STORED_KEY]),
    )


def test_a_failed_push_leaves_the_old_key_on_the_gateway(
    fake_cluster: FakeCluster,
    keyring_store: FakeKeyring,
    web: WebFake,
    gateway: KeyGateway,
    old_key: str,
    product_base: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The push refuses a session that keeps secrets in memory only. The Service keeps the key
    of its Secret, which works."""
    monkeypatch.setenv("DEVOPS_CLI_HEADLESS_AUTH", "true")

    result = _replace()

    message = _message(result)
    assert result.exit_code != 0
    assert "stopped at the step `push the Secret`" in message
    assert "Each older key stays on the gateway" in message
    assert (_requests(web, "/key/delete"), _live_key(fake_cluster)) == ([], STORED_KEY)
    assert gateway.holders(ALIAS) == [STORED_KEY]


def test_a_failed_keyring_write_names_the_id_of_the_new_key(
    gateway: KeyGateway,
    old_key: str,
    product_base: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The new key is on the gateway and in no keyring, so the error names its id there. The id
    is the hash that the gateway gave: the command hashes no key."""

    def refuse(_entry: str, _value: str) -> None:
        raise SecretStorageError("The keyring is locked.")

    monkeypatch.setattr(roadmap_key_bootstrap, "keyring_write", refuse)

    result = _replace()

    message = _message(result)
    assert result.exit_code != 0
    assert "stopped at the step `store the key in the keyring`" in message
    assert "the id hash-0001 on the gateway" in message
    assert sorted(gateway.keys) == sorted([STORED_KEY, FIRST_MINT])


def test_a_second_run_after_a_failed_run_leaves_one_key_under_the_alias(
    gateway: KeyGateway, old_key: str, product_base: Path
) -> None:
    gateway.refused["/key/delete"] = 500
    _replace()
    del gateway.refused["/key/delete"]

    result = _replace()

    assert (result.exit_code, list(gateway.keys), gateway.holders(ALIAS)) == (
        0,
        [SECOND_MINT],
        [SECOND_MINT],
    )
    assert sorted(gateway.deleted) == sorted([FIRST_MINT, STORED_KEY])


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
