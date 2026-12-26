"""The environment variables that set devops-cli, as views of the settings that declare them.

A settings field declares that a variable sets it with a `Variable` marker, and its description
with `Field(description=...)`. A credential is declared once in `CREDENTIALS`. Every list of
settings, variables and keyring entries that a command, the docs or the secret resolver reads is
derived here from those two declarations (#2444).
"""

from __future__ import annotations

import functools
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict

from devops_cli.config.constants import CONST_CONFIG_OVERRIDE_ENV, CONST_PROJECT_CONFIG_ENV
from devops_cli.config.defaults import DEFAULT_OTEL_ENDPOINT, DEFAULT_OTEL_METRIC_EXPORT_INTERVAL_MS

if TYPE_CHECKING:
    from pydantic.fields import FieldInfo

ENV_AGENT_GRANT = "DEVOPS_CLI_AGENT_GRANT"
# OpenTelemetry's own name for the collector. devops-cli reads it only when its configuration
# names no `telemetry.endpoint`.
ENV_OTEL_EXPORTER_OTLP_ENDPOINT = "OTEL_EXPORTER_OTLP_ENDPOINT"
# OpenTelemetry's own switch that turns the SDK off for every signal (#10392).
ENV_OTEL_SDK_DISABLED = "OTEL_SDK_DISABLED"
# OpenTelemetry's own name for the milliseconds between two metric exports (#5916).
ENV_OTEL_METRIC_EXPORT_INTERVAL = "OTEL_METRIC_EXPORT_INTERVAL"

_VARIABLE_PREFIX = "DEVOPS_CLI"


@dataclass(frozen=True)
class Variable:
    """Marks a settings field that an environment variable sets.

    The variable is `DEVOPS_CLI_` and the field's dotted key in upper case, with `_` for `.`. On a
    field that holds a section, `fields` names the section's fields that a variable sets, for a
    section model that several fields share, and `segment` takes the place of the field's name in
    the variables of the fields under it.
    """

    fields: tuple[str, ...] = ()
    segment: str | None = None


@dataclass(frozen=True)
class Credential:
    """A secret setting: the OS keyring holds it, and a variable or Vault can give it.

    `aliases` are other variables that hold it, such as the name its own tool reads. `in_file`
    lets the config file hold it, in the settings field of the same key. `keyring` names the
    keyring entry when it is not the key with `_` for `.`.
    """

    key: str
    description: str
    aliases: tuple[str, ...] = ()
    in_file: bool = False
    keyring: str | None = None

    @property
    def keyring_name(self) -> str:
        return self.keyring or self.key.replace(".", "_")

    @property
    def env_vars(self) -> tuple[str, ...]:
        """The variables that hold the credential, in the order the resolver reads them."""
        return (_variable_name(self.key.split(".")), *self.aliases)


CREDENTIALS: tuple[Credential, ...] = (
    Credential("grafana.token", "Grafana API token (stored in OS keyring)"),
    Credential("grafana.password", "Grafana admin password (stored in OS keyring)"),
    Credential(
        "grafana.mcp_token",
        "Token of a Grafana service account with role Viewer, which `devops k8s push-secrets` "
        "writes to key DEVOPS_CLI_GRAFANA_TOKEN of Secret devops/mcp-server (stored in OS keyring)",
    ),
    Credential("argocd.token", "ArgoCD API token (stored in OS keyring)"),
    Credential("argocd.password", "ArgoCD admin password (stored in OS keyring)"),
    Credential(
        "argocd.mcp_token",
        "API token of the read-only Argo CD account mcp-server, which `devops k8s push-secrets` "
        "writes to key DEVOPS_CLI_ARGOCD_TOKEN of Secret devops/mcp-server (stored in OS keyring)",
    ),
    Credential(
        "argocd.github_app_private_key",
        "PEM private key of the GitHub App that Argo CD's GitHub notifier acts as (stored in OS "
        "keyring)",
    ),
    Credential(
        "renovate.github_app_private_key",
        "PEM private key of the GitHub App that self-hosted Renovate acts as. `devops gh "
        "app-token --app renovate` signs the App's JWT with it (stored in OS keyring)",
    ),
    Credential(
        "tf.github_reader.private_key",
        "PEM private key of the `devops-settings-reader` GitHub App used for agent `devops tf` "
        "plans on `tf/github` stacks (stored in OS keyring)",
    ),
    Credential(
        "infra.ssh_private_key",
        "OpenSSH private key of the infra SSH key, which `devops k8s push-secrets` writes to key "
        "id_ed25519 of Secret devops/infra-ssh-key for the Ansible runs of the infra-drift "
        "Workflow and of the agent container of the infra rows (stored in OS keyring)",
    ),
    Credential(
        "github.release_app_private_key",
        "PEM private key of the release App, which `devops repos onboard` seals into the secret "
        "RELEASE_APP_PRIVATE_KEY of the environment release (stored in OS keyring)",
    ),
    Credential("ai.api_key", "AI API key (stored in OS keyring)"),
    Credential("qdrant.api_key", "Qdrant API key (stored in OS keyring)", in_file=True),
    Credential(
        "qdrant.read_only_api_key",
        "Qdrant read-only API key, which `devops k8s push-secrets` writes to Secret "
        "devops/devops-cli for the pods that load that Secret with envFrom (stored in OS keyring)",
    ),
    Credential(
        "valkey.password", "Valkey authentication password (stored in OS keyring)", in_file=True
    ),
    Credential(
        "roadmap.state.password",
        "Password of the ACL user that `roadmap.state.username` names on the roadmap state Valkey "
        "(stored in OS keyring)",
    ),
    Credential(
        "roadmap.state.sweep_password",
        "Password of the ACL user sweep of the roadmap state Valkey, which only "
        "`devops k8s valkey-roadmap-check` reads; its Job gets it from Secret "
        "devops/valkey-roadmap-auth (stored in OS keyring)",
    ),
    Credential(
        "roadmap.state.brain_password",
        "Password of the ACL user brain of the roadmap state Valkey, with which "
        "`devops roadmap sweep` writes the brain keys; its Job gets it from Secret "
        "devops/valkey-roadmap-auth (stored in OS keyring)",
    ),
    Credential(
        "roadmap.state.metrics_password",
        "Password of the ACL user metrics of the roadmap state Valkey, which only "
        "`devops k8s valkey-roadmap-check` reads; its Job gets it from Secret "
        "devops/valkey-roadmap-auth (stored in OS keyring)",
    ),
    Credential(
        "gitea.admin_password",
        "Password of Gitea's admin user, which `devops k8s push-secrets` writes to Secret "
        "gitea/gitea-admin (stored in OS keyring)",
    ),
    Credential("gitea.token", "Gitea API token (stored in OS keyring)"),
    Credential(
        "gitea.argocd_token",
        "Gitea token with read:repository scope for Argo CD repo-creds (stored in OS keyring)",
    ),
    Credential(
        "gitea.gate_token",
        "Token with read:repository scope of the read-only Gitea user branch-gate, which "
        "`devops k8s push-secrets` writes to Secret devops/branch-gate-gitea for the pods of "
        "WorkflowTemplate branch-gate (stored in OS keyring)",
    ),
    Credential(
        "cloudflare.api_token",
        "Cloudflare API Token (stored in OS keyring)",
        aliases=("CLOUDFLARE_API_TOKEN",),
    ),
    Credential(
        "cloudflare.tunnel_token",
        "Cloudflare Tunnel token that `devops k8s push-secrets` writes to the cluster (stored in "
        "OS keyring)",
    ),
    Credential(
        "service.github_app.webhook_secret",
        "HMAC-SHA256 webhook secret for incoming GitHub App webhooks",
    ),
    Credential(
        "service.github_app.private_key",
        "PEM private key of the GitHub App (stored in OS keyring). A process whose environment "
        "holds it acts as the App",
    ),
    Credential(
        "service.api.cli_token",
        "Bearer token with which `devops roadmap service` reads the roadmap Service read API, the "
        "token `cli` of `service.api.tokens`. `devops k8s push-secrets` writes it to Secret "
        "devops/devops-cli (stored in OS keyring)",
        keyring="roadmap_api_token_cli",
    ),
    Credential(
        "firecrawl.api_key",
        "API key for the Firecrawl web search API",
        aliases=("FIRECRAWL_API_KEY",),
        in_file=True,
    ),
    Credential(
        "gemini.api_key",
        "Google Gemini API key that `devops k8s push-secrets` writes to the LLM gateway Secret "
        "(stored in OS keyring)",
    ),
    Credential(
        "openrouter.api_key",
        "OpenRouter API key that `devops k8s push-secrets` writes to the LLM gateway Secret "
        "(stored in OS keyring)",
    ),
    Credential(
        "openrouter.management_key",
        "OpenRouter management key that reads the activity of the account for the daily spend "
        "reconciliation, and that `devops k8s push-secrets` writes to Secret "
        "devops/openrouter-activity (stored in OS keyring). A person creates it in the OpenRouter "
        "dashboard: the inference key of the gateway cannot read the activity (#8342)",
    ),
    Credential(
        "anthropic.api_key",
        "Anthropic API key that `devops k8s push-secrets` writes to the LLM gateway Secret "
        "(stored in OS keyring)",
    ),
    Credential(
        "mattermost.alerts_hook",
        "Mattermost incoming webhook token for the alerts channel (stored in OS keyring)",
    ),
    Credential(
        "healthchecks.ping_url",
        "Ping URL of the outside Healthchecks check for the Alertmanager Watchdog heartbeat "
        "(stored in OS keyring)",
    ),
    Credential(
        "mattermost.deploys_hook",
        "Mattermost incoming webhook token for the deploys channel (stored in OS keyring)",
    ),
    Credential(
        "roadmap.brain.token",
        "Bearer token of the brain endpoint, which `devops mcp serve --role brain` requires from "
        "every request and refuses to start without. It names the client ws-1. It is never "
        "`mcp.token`. `devops k8s push-secrets` writes it to Secret devops/brain-mcp (stored in "
        "OS keyring)",
    ),
    Credential(
        "mcp.token",
        "Bearer token that `devops mcp serve --transport streamable-http` requires from every "
        "request, and refuses to start without. `devops k8s push-secrets` writes it to Secret "
        "devops/mcp-server and to the stage and implement client keys of Secret devops/devops-cli "
        "(stored in OS keyring)",
    ),
    Credential(
        "mcp.stage_token",
        "Bearer token for the stage job MCP client to connect to the MCP server's planning role "
        "(stored in OS keyring)",
    ),
    Credential(
        "mcp.implement_token",
        "Bearer token for the implement job MCP client to connect to the MCP server's implementation role "
        "(stored in OS keyring)",
    ),
    Credential(
        "store.access_key_id",
        "Content store S3 access key ID (stored in OS keyring)",
    ),
    Credential(
        "store.secret_access_key",
        "Content store S3 secret access key (stored in OS keyring)",
    ),
    Credential(
        "devcontainer.backup_password",
        "Password of the restic repository of the agent state (stored in OS keyring)",
    ),
    Credential(
        "devcontainer.backup_access_key_id",
        "S3 access key ID for the restic repository of the agent state (stored in OS keyring)",
    ),
    Credential(
        "devcontainer.backup_secret_access_key",
        "S3 secret access key for the restic repository of the agent state (stored in OS keyring)",
    ),
)

_CREDENTIALS_BY_KEY: dict[str, Credential] = {c.key: c for c in CREDENTIALS}


def credential(key: str) -> Credential:
    """The credential declared for `key`; a key that names no credential raises `KeyError`."""
    return _CREDENTIALS_BY_KEY[key]


def secret_keys() -> frozenset[str]:
    """The dotted keys of every credential."""
    return frozenset(_CREDENTIALS_BY_KEY)


def keyring_names() -> dict[str, str]:
    """The OS keyring entry of each credential, by dotted key."""
    return {c.key: c.keyring_name for c in CREDENTIALS}


def _variable_name(parts: list[str] | tuple[str, ...]) -> str:
    return "_".join((_VARIABLE_PREFIX, *(part.upper() for part in parts)))


def _marker(info: FieldInfo) -> Variable | None:
    return next((m for m in info.metadata if isinstance(m, Variable)), None)


def _section(info: FieldInfo) -> type[BaseModel] | None:
    annotation = info.annotation
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return annotation
    return None


def _declared(
    model: type[BaseModel],
    key: tuple[str, ...],
    names: tuple[str, ...],
    only: tuple[str, ...] | None,
) -> Iterator[tuple[str, str, FieldInfo]]:
    for name, info in model.model_fields.items():
        marker = _marker(info)
        field_key = (*key, name)
        field_names = (*names, marker.segment if marker and marker.segment else name)
        section = _section(info)
        if section is not None:
            yield from _declared(
                section, field_key, field_names, marker.fields if marker and marker.fields else None
            )
        elif (name in only) if only is not None else marker is not None:
            yield ".".join(field_key), _variable_name(field_names), info


@functools.cache
def _settings_declarations() -> tuple[tuple[str, str, str], ...]:
    # Imported here: the settings module reads the markers and the credentials from this one.
    from devops_cli.config.settings import Settings

    return tuple(
        (key, variable, info.description or "")
        for key, variable, info in _declared(Settings, (), (), None)
    )


def reset_declarations_cache() -> None:
    """Forget the declarations read from the settings model, so the next read walks it again."""
    _settings_declarations.cache_clear()


def setting_variables() -> dict[str, str]:
    """The variable of each setting that one sets, by dotted key, credentials apart."""
    return {key: variable for key, variable, _ in _settings_declarations()}


def option_env_vars() -> dict[str, str]:
    """The variable of each setting and of each credential, by dotted key."""
    return {**setting_variables(), **{c.key: c.env_vars[0] for c in CREDENTIALS}}


def env_var_for_option(option_key: str) -> str | None:
    """The variable of a setting or a credential, or None for a key that no variable sets."""
    return option_env_vars().get(option_key)


class EnvVarSpec(BaseModel):
    """One environment variable that devops-cli reads, as `devops config env` and the docs list it."""

    model_config = ConfigDict(frozen=True)

    env_var: str
    option_key: str | None = None
    is_secret: bool = False
    description: str = ""

    def __init__(
        self,
        env_var: str,
        option_key: str | None = None,
        is_secret: bool = False,
        description: str = "",
        **kwargs: Any,
    ) -> None:
        super().__init__(
            env_var=env_var,
            option_key=option_key,
            is_secret=is_secret,
            description=description,
            **kwargs,
        )


def _credential_spec(entry: Credential) -> EnvVarSpec:
    also = "".join(f" Also read from `{alias}`." for alias in entry.aliases)
    return EnvVarSpec(entry.env_vars[0], entry.key, True, f"{entry.description}{also}")


def get_all_env_var_specs() -> list[EnvVarSpec]:
    """Every variable that devops-cli reads for its configuration, settings and credentials by key."""
    settings = [
        EnvVarSpec(variable, key, False, description)
        for key, variable, description in _settings_declarations()
    ]
    credentials = [_credential_spec(entry) for entry in CREDENTIALS]
    return [
        EnvVarSpec(
            CONST_PROJECT_CONFIG_ENV,
            None,
            False,
            "Absolute path to project configuration file; outside devops-cli's own "
            "repository, the only one a review command reads (`devops review`, `devops ai review`, "
            "`devops roadmap review`)",
        ),
        EnvVarSpec(
            CONST_CONFIG_OVERRIDE_ENV,
            None,
            False,
            "Absolute path to an override configuration file layered above `DEVOPS_CLI_CONFIG`, "
            "the project config, and the global config, and below `DEVOPS_CLI_*` variables",
        ),
        EnvVarSpec(
            ENV_OTEL_EXPORTER_OTLP_ENDPOINT,
            None,
            False,
            "OpenTelemetry's standard collector variable, read only when `telemetry.endpoint` "
            f"is unset (default: {DEFAULT_OTEL_ENDPOINT})",
        ),
        EnvVarSpec(
            ENV_OTEL_SDK_DISABLED,
            None,
            False,
            "OpenTelemetry's standard switch: `true` turns telemetry off for every signal, and the "
            "tracer of the process reads no settings (default: false)",
        ),
        EnvVarSpec(
            ENV_OTEL_METRIC_EXPORT_INTERVAL,
            None,
            False,
            "OpenTelemetry's standard interval of the metric export, in milliseconds: a process "
            "that runs on exports its metrics at this interval, and once more when it ends "
            f"(default: {DEFAULT_OTEL_METRIC_EXPORT_INTERVAL_MS:.0f})",
        ),
        *sorted([*settings, *credentials], key=lambda spec: spec.option_key or ""),
    ]
