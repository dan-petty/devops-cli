"""Bootstrap LiteLLM virtual key and Secret for roadmap-service (#5741)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

import httpx2
import typer
from pydantic import ValidationError

import devops_cli.commands.k8s.cluster_runtime as runtime
from devops_cli.commands.k8s.cluster_secret_push import run_push
from devops_cli.config.defaults import DEFAULT_AI_GATEWAY_URL, DEFAULT_HTTP_TIMEOUT_SECONDS
from devops_cli.config.env import credential
from devops_cli.config.os_keyring import SecretStorageError, keyring_read, keyring_write
from devops_cli.config.settings import AIConfig, AITasksConfig, load_settings
from devops_cli.config.yaml_errors import load_yaml, parse_config_yaml
from devops_cli.dry_run import dry_run_class, is_dry_run, render_dry_run_result
from devops_cli.exceptions.k8s import ClusterSecretPushError
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client
from devops_cli.k8s.cluster_secrets import (
    ClusterSecret,
    KeyringSource,
    SecretEntry,
    SecretKeyRef,
    Workload,
)
from devops_cli.k8s.configmap import _CONFIG_KEY, _TEMPLATE_FILENAME
from devops_cli.k8s.environment import PRODUCT_OPTION, resolve_product_root
from devops_cli.k8s.secret_push import PushMode, PushOptions, _LiveSecrets
from devops_cli.lang import HELP
from devops_cli.output import print_info, print_success
from devops_cli.security.sanitizer import mask_secrets

KEYRING_ENTRY = credential("roadmap_service.llm_key").keyring_name
TARGET_REF = "devops/roadmap-service-llm-key"


# The start of each error of `_service_models`. The command reads the names before any request.
_NO_MODEL_NAMES = (
    "No key was minted or changed. Cannot read the model names of the Service configuration"
)


def _service_ai_section(path: Path) -> object:
    """The section `ai` of the Service configuration in the ConfigMap manifest `path`, or None
    when the manifest holds none. `load_yaml` reads the manifest and the config in it, so each
    text that is not YAML gets one form of error: its line and column, and no text of the file."""
    manifest = load_yaml(
        lambda: parse_config_yaml(path.read_text(encoding="utf-8")),
        name=str(path),
        action=_NO_MODEL_NAMES,
    )
    data = manifest.get("data") if isinstance(manifest, dict) else None
    text = data.get(_CONFIG_KEY) if isinstance(data, dict) else None
    if not isinstance(text, str):
        return None
    config = load_yaml(
        lambda: parse_config_yaml(text), name=f"{_CONFIG_KEY} of {path}", action=_NO_MODEL_NAMES
    )
    return config.get("ai") if isinstance(config, dict) else None


def _service_models(product_dir: Path | None) -> list[str]:
    """Each model that the Service configuration names: `ai.model`, `ai.decision_model` and the
    model of each task of `ai.tasks`, sorted, with each name one time.

    The source is `configmap.yaml` of the product base, from which ConfigMap `devops-cli-config`
    comes. `AIConfig` reads its section `ai`, so the list also holds the code default of a task
    that the file does not set, and a new task needs no change here (#8175). Each error names the
    file and its cause: no file, no YAML, no section `ai`, or the setting that `AIConfig` refuses.
    """
    path = resolve_product_root(product_dir) / _TEMPLATE_FILENAME
    try:
        section = _service_ai_section(path)
    except OSError as exc:
        raise ClusterSecretPushError(
            f"{_NO_MODEL_NAMES}: {path} ({type(exc).__name__}). Run the command in a checkout "
            f"of devops-cli, or give {PRODUCT_OPTION} or --models."
        ) from exc
    if not isinstance(section, dict):
        raise ClusterSecretPushError(
            f"{_NO_MODEL_NAMES}: {path} holds no section ai in {_CONFIG_KEY}."
        )
    try:
        ai = AIConfig.model_validate(section)
    except ValidationError as exc:
        # `AIConfig` hides the input, so the error holds the setting and the reason only.
        refused = exc.errors(include_url=False, include_input=False)[0]
        setting = ".".join(("ai", *(str(part) for part in refused["loc"])))
        raise ClusterSecretPushError(
            f"{_NO_MODEL_NAMES}: {path} sets {setting}: {refused['msg']}."
        ) from exc
    tasks = (getattr(ai.tasks, task).model for task in AITasksConfig.model_fields)
    return sorted({name for name in (ai.model, ai.decision_model, *tasks) if name})


def _model_names(models: str | None, product_dir: Path | None) -> list[str]:
    """The model names that the command gives the key: the names of `--models`, or each model
    of the Service configuration. A key that permits no model of the Service stops each call of
    the Service (#8175), so the command reads the names before any request."""
    if models is None:
        return _service_models(product_dir)
    names = [name.strip() for name in models.split(",") if name.strip()]
    if not names:
        raise typer.BadParameter(
            "Give one model name or more: the gateway reads an empty list as each model.",
            param_hint="--models",
        )
    return names


def _resolve_master_key(context: str | None) -> str:
    """Read the master key of the LLM gateway from Secret llm/llm-gateway-secrets."""
    lives = _LiveSecrets(context)
    key = lives.value(SecretKeyRef("llm", "llm-gateway-secrets", "master-key"))
    if not key:
        raise ClusterSecretPushError(
            "Master key not found in Secret llm/llm-gateway-secrets (key: master-key)."
        )
    return key


@dataclass(frozen=True)
class _Gateway:
    """The key endpoints of the LLM gateway (LiteLLM), which the master key calls."""

    base_url: str
    master_key: str
    level: EgressLevel

    def call(
        self,
        method: str,
        path: str,
        *,
        absent: tuple[int, ...] = (),
        bearer: str | None = None,
        **content: Any,
    ) -> dict[str, Any] | None:
        """Send one request to a key endpoint and return the JSON object of its answer. The
        request carries the master key, or `bearer` when given. An HTTP status in `absent` gives
        None: the gateway holds no such key."""
        timeout = httpx2.Timeout(DEFAULT_HTTP_TIMEOUT_SECONDS)
        try:
            with http_client(self.level, timeout=timeout) as client:
                resp = client.request(
                    method,
                    f"{self.base_url}{path}",
                    headers={"Authorization": f"Bearer {bearer or self.master_key}"},
                    **content,
                )
        except httpx2.HTTPError as exc:
            raise ClusterSecretPushError(f"HTTP error communicating with gateway: {exc}") from exc
        if resp.status_code in absent:
            return None
        if resp.status_code not in (httpx2.codes.OK, httpx2.codes.CREATED):
            raise ClusterSecretPushError(
                f"The gateway refused {method} {path} ({resp.status_code}): "
                f"{mask_secrets(resp.text[:200])}"
            )
        answer = resp.json()
        return answer if isinstance(answer, dict) else {}


def _gateway(gateway_url: str | None, master_key: str) -> _Gateway:
    """The gateway at `gateway_url`, or at the gateway URL of the settings."""
    ai_config = load_settings().ai
    raw_url = gateway_url or ai_config.gateway_url or DEFAULT_AI_GATEWAY_URL
    level = EgressLevel.PRIVATE if ai_config.allow_private_network else EgressLevel.LOOPBACK
    return _Gateway(raw_url.removesuffix("/v1").rstrip("/"), master_key, level)


def _mint(
    gateway: _Gateway, *, budget: float, budget_duration: str, rpm: int, models: list[str]
) -> tuple[str, str]:
    """Mint a scoped virtual key with no alias: an alias is unique on the gateway, and the old
    key holds it until the Secret holds the new key. The gateway sets the spend of the key to 0
    again after each `budget_duration`. The result is the key and its id on the gateway, the hash
    that the gateway gives as `token`."""
    payload = {
        "max_budget": budget,
        "budget_duration": budget_duration,
        "rpm_limit": rpm,
        "models": models,
    }
    answer = gateway.call("POST", "/key/generate", json=payload) or {}
    key = answer.get("key")
    if not key or not isinstance(key, str):
        raise ClusterSecretPushError("Gateway response contained no virtual key string.")
    return key, str(answer.get("token") or "unknown")


# This command has no option `--rotate`, so the message of a live value that differs from the
# keyring names the two commands that replace the live value.
_DIFFERS_HINT = (
    f"Run `devops k8s push-secrets --only {TARGET_REF} --rotate` to replace them with the "
    "keyring's, or run `devops k8s bootstrap-roadmap-key --force` to replace both with a new key."
)


_ROADMAP_SERVICE_LLM_KEY_SECRET = ClusterSecret(
    namespace="devops",
    name="roadmap-service-llm-key",
    stack="devops",
    entries=(
        SecretEntry(
            "api-key",
            KeyringSource.for_credential("roadmap_service.llm_key"),
            required=False,
        ),
    ),
    restarts=(Workload("deployment", "roadmap-service"),),
    labels={"app.kubernetes.io/name": "roadmap-service"},
)


def _push_roadmap_secret(context: str | None, *, rotate: bool = False) -> None:
    """Push Secret devops/roadmap-service-llm-key to the cluster. With `rotate`, the keyring
    value replaces a live value that differs, as `devops k8s push-secrets --rotate` does."""
    options = PushOptions(context=context, rotate=rotate, differs_hint=_DIFFERS_HINT)
    run_push((_ROADMAP_SERVICE_LLM_KEY_SECRET,), options, mode=PushMode.PUSH)


def _permit_models(gateway: _Gateway, key: str, models: list[str]) -> None:
    """Give the stored `key` each name of `models` that it does not hold. The update is in place:
    the key value stays, so no workload restarts. No name of the key goes, because the owner
    adds the fallback group of the gateway by hand."""
    # With no `key` in the query, the gateway answers for the key in the Authorization header,
    # so the key stays out of the URL and the access log. A deleted key gets HTTP 401.
    answer = gateway.call("GET", "/key/info", absent=(httpx2.codes.UNAUTHORIZED,), bearer=key)
    info = (answer or {}).get("info")
    if not isinstance(info, dict):
        raise ClusterSecretPushError(
            "The gateway holds no key with the value of the keyring. Run "
            "`devops k8s bootstrap-roadmap-key --force` to mint a new key."
        )
    held = list(info.get("models") or [])
    missing = [name for name in models if name not in held]
    if not held:
        print_info("The stored key has no model list, which permits each model. No change.")
    elif missing:
        gateway.call("POST", "/key/update", json={"key": key, "models": [*held, *missing]})
        print_success(f"The stored key now also permits: {', '.join(missing)}.")
    else:
        print_info("The stored key permits each model name. No change.")


# The steps of a run, as the dry run prints them. In a key replacement the old key works until
# the Secret holds the new key and the rollout of the Service passes, so the delete comes after
# the push. The alias is unique, so it comes last.
_READ_NAMES = "read the model names of the stored key"
_ADD_NAMES = "add each model name that the key does not hold"
_MINT = "mint a key with no alias"
_STORE = "store the key in the keyring"
_PUSH = "push the Secret"
_DELETE = "delete the old key"
_ALIAS = "give the new key the alias"
_AGAIN = (
    "Correct the cause, then run `devops k8s bootstrap-roadmap-key --force` again: "
    "a second run is safe."
)


@contextmanager
def _step(name: str, state: str) -> Iterator[None]:
    """One step of a key replacement after the mint. A failure names the step and `state`: what
    the keyring, the Secret and the gateway hold."""
    stopped = f"The key replacement stopped at the step `{name}`"
    try:
        yield
    except typer.Exit as exc:  # The push printed its cause.
        raise ClusterSecretPushError(f"{stopped}. {state} {_AGAIN}") from exc
    except (ClusterSecretPushError, SecretStorageError) as exc:
        cause = str(exc).rstrip(".")
        raise ClusterSecretPushError(f"{stopped}: {cause}. {state} {_AGAIN}") from exc


def _replace_key(
    gateway: _Gateway,
    context: str | None,
    new_key: str,
    new_id: str,
    *,
    old_key: str | None,
    alias: str,
) -> None:
    """Make `new_key`, a minted key with no alias, the one key of `alias`: in the keyring, in
    the Secret and on the gateway. `old_key` is the key that the keyring held before the run."""
    with _step(
        _STORE,
        "The gateway holds a new key with no alias that no keyring and no Secret holds: delete "
        f"the key with the id {new_id} on the gateway. The keyring, the Secret and "
        "each older key are as before the run.",
    ):
        keyring_write(KEYRING_ENTRY, new_key)
    with _step(
        _PUSH,
        "The keyring holds the new key, which has no alias on the gateway. Each older key stays "
        "on the gateway, so the Service keeps a key that works.",
    ):
        _push_roadmap_secret(context, rotate=True)
    held = "The keyring and the Secret hold the new key, which has no alias on the gateway."
    with _step(_DELETE, f"{held} An older key can stay on the gateway."):
        # HTTP 404 means that no key holds the alias, or that the first request deleted the
        # stored key, which usually holds the alias.
        gateway.call(
            "POST", "/key/delete", absent=(httpx2.codes.NOT_FOUND,), json={"key_aliases": [alias]}
        )
        if old_key:
            gateway.call(
                "POST", "/key/delete", absent=(httpx2.codes.NOT_FOUND,), json={"keys": [old_key]}
            )
    with _step(_ALIAS, f"{held} No older key holds the alias."):
        gateway.call("POST", "/key/update", json={"key": new_key, "key_alias": alias})


@dry_run_class("request-plan")
def bootstrap_roadmap_key(
    context: Annotated[
        str | None, typer.Option("--context", "-c", help=HELP.options.context)
    ] = None,
    models: Annotated[
        str | None,
        typer.Option(
            "--models",
            "-m",
            help=(
                "Allowed models for the virtual key, comma-separated. Default: each model that "
                "the Service configuration names (configmap.yaml of the product base). With a "
                "stored key and no --force, the command adds these names to the key."
            ),
        ),
    ] = None,
    product_dir: Annotated[
        Path | None, typer.Option(PRODUCT_OPTION, help=HELP.k8s.product_dir)
    ] = None,
    budget: Annotated[
        float,
        typer.Option(
            "--budget",
            "-b",
            help="Max spend in USD for the virtual key in each budget period.",
        ),
    ] = 50.0,
    budget_duration: Annotated[
        str,
        typer.Option(
            "--budget-duration",
            help=(
                "The budget period, such as 7d or 30d: the gateway sets the spend of the key "
                "to 0 again after each period."
            ),
        ),
    ] = "7d",
    rpm: Annotated[
        int, typer.Option("--rpm", help="Requests-per-minute rate limit for the virtual key.")
    ] = 60,
    alias: Annotated[
        str, typer.Option("--alias", help="Key alias on the LiteLLM gateway.")
    ] = "roadmap-service",
    gateway_url: Annotated[
        str | None, typer.Option("--gateway-url", "-u", help="Gateway URL override.")
    ] = None,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            "-f",
            help=(
                "Replace the key: mint a new key, write it to the keyring and the Secret, "
                "restart the Service and wait for the rollout, then delete the old key on the "
                "gateway."
            ),
        ),
    ] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Bootstrap LiteLLM virtual key and Secret for roadmap-service.

    With no stored key, or with --force, mint a key and make it the one key of the alias: in
    the keyring, in the Secret and on the gateway. With a stored key, add each model name that
    the key does not hold, keep the key value, and push the Secret. The options --budget,
    --budget-duration, --rpm and --alias apply only when the command mints a key.
    """
    effective_context = runtime.resolve_effective_context(context)
    if effective_context:
        runtime._validate_kubeconfig_context_name(effective_context, "context")

    stored_key = keyring_read(KEYRING_ENTRY)
    mint = force or not stored_key
    model_list = _model_names(models, product_dir)

    if dry_run or is_dry_run():
        options = {"budget": budget, "budget_duration": budget_duration, "rpm": rpm}
        render_dry_run_result(
            command="devops k8s bootstrap-roadmap-key",
            target=TARGET_REF,
            action="bootstrap_roadmap_key" if mint else "bootstrap_roadmap_key_existing",
            details={
                "alias": alias,
                **(options if mint else {}),
                "models": model_list,
                "context": effective_context,
                "existing_key": not mint,
                "steps": (
                    [_MINT, _STORE, _PUSH, _DELETE, _ALIAS]
                    if mint
                    else [_READ_NAMES, _ADD_NAMES, _PUSH]
                ),
            },
        )
        return

    gateway = _gateway(gateway_url, _resolve_master_key(effective_context))
    if stored_key and not force:
        _permit_models(gateway, stored_key, model_list)
        _push_roadmap_secret(effective_context)
        print_success(f"Secret {TARGET_REF} verified and pushed to cluster.")
        return

    new_key, new_id = _mint(
        gateway, budget=budget, budget_duration=budget_duration, rpm=rpm, models=model_list
    )
    _replace_key(gateway, effective_context, new_key, new_id, old_key=stored_key, alias=alias)
    print_success(
        f"The keyring and Secret {TARGET_REF} hold the new key of the roadmap Service, the one "
        f"key under the alias {alias}."
    )
