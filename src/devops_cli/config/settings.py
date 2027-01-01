"""Configuration settings resolution and Pydantic models."""

from __future__ import annotations

import copy
import json
import logging
import operator
import os
import re
import stat
import threading
import time
import types
import typing
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, ClassVar, Literal, Self

import httpx2
from pydantic import (
    AfterValidator,
    AnyHttpUrl,
    AnyUrl,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    StringConstraints,
    TypeAdapter,
    UrlConstraints,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

from devops_cli.config.constants import (
    CONST_AI_GATEWAY_PROVIDER,
    CONST_AI_JEV_MODEL,
    CONST_AI_JEV_MODEL_TARGET_RE,
    CONST_AI_JEV_SYSTEM_ONE_PREFIXES,
    CONST_K8S_LABEL_RE,
    CONST_ROADMAP_IMPLEMENT_DEADLINE_CAP_SECONDS,
    CONST_ROADMAP_LIMIT_CEILING_FACTOR,
    CONST_ROADMAP_REFINE_MAX_TRIES,
    CONST_ROADMAP_REFINE_MAX_TRIES_CEILING,
    CONST_ROADMAP_SIZE_OPTIONS,
    CONST_ROADMAP_STAGE_JOB_DEADLINE_SECONDS,
    CONST_ROADMAP_STAGE_JOB_MARGIN_SECONDS,
    CONST_SETTINGS_CACHE_SETTLE_SECONDS,
)
from devops_cli.config.constants import (
    CONST_CONFIG_OVERRIDE_ENV as CONFIG_OVERRIDE_ENV,
)
from devops_cli.config.constants import (
    CONST_CONFIG_PATH as CONFIG_PATH,
)
from devops_cli.config.constants import (
    CONST_PROJECT_CONFIG_CANDIDATES as PROJECT_CONFIG_CANDIDATES,
)
from devops_cli.config.constants import (
    CONST_PROJECT_CONFIG_ENV as PROJECT_CONFIG_ENV,
)
from devops_cli.config.defaults import (
    DEFAULT_AI_BRAIN_REVIEW_MAX_TOKENS,
    DEFAULT_AI_CONTEXT_WINDOW,
    DEFAULT_AI_GATEWAY_ENABLED,
    DEFAULT_AI_GATEWAY_PROVIDER,
    DEFAULT_AI_HARDWARE_COST_USD,
    DEFAULT_AI_IMPLEMENT_CONTEXT_WINDOW,
    DEFAULT_AI_IMPLEMENT_MODEL,
    DEFAULT_AI_MAX_RETRIES,
    DEFAULT_AI_MODEL,
    DEFAULT_AI_PROVIDER,
    DEFAULT_AI_REFERENCE_EMBEDDING_MODEL,
    DEFAULT_AI_REFERENCE_MODEL,
    DEFAULT_AI_REFERENCE_PROVIDER,
    DEFAULT_AI_REQUEST_TIMEOUT_SECONDS,
    DEFAULT_AI_REVIEW_CONTEXT_WINDOW,
    DEFAULT_AI_REVIEW_MODEL,
    DEFAULT_AI_REVIEW_REASONING_EFFORT,
    DEFAULT_AI_SUPPORTS_REASONING,
    DEFAULT_AI_TASK_JOB_CONTEXT_WINDOW,
    DEFAULT_AI_TASK_JOB_MAX_TOKENS,
    DEFAULT_AI_TASK_JOB_MODEL,
    DEFAULT_AI_TASK_JOB_REASONING_EFFORT,
    DEFAULT_AI_TEMPERATURE,
    DEFAULT_AI_TOP_P,
    DEFAULT_ANALYSIS_DATA_DIR,
    DEFAULT_ARGOCD_ROOT_APPLICATIONS,
    DEFAULT_ARTIFACTS_MAX_BYTES,
    DEFAULT_AUDIT_LOG_PATH,
    DEFAULT_BENCHMARKS_DATA_DIR,
    DEFAULT_CACHE_DATA_DIR,
    DEFAULT_CLOUDFLARE_ACCESS_ALLOW_POLICY_NAME,
    DEFAULT_CLOUDFLARE_ACCESS_APPLICATION_NAME,
    DEFAULT_CLOUDFLARE_ACCESS_BYPASS_POLICY_NAME,
    DEFAULT_DATA_DIR,
    DEFAULT_FEEDBACK_DATASET_PATH,
    DEFAULT_GITEA_APPLICATIONS,
    DEFAULT_GITEA_GITHUB_BRANCHES,
    DEFAULT_GITHUB_TEMPLATE_REPOSITORY,
    DEFAULT_HTTP_TIMEOUT_SECONDS,
    DEFAULT_INFRA_DRAIN_TIMEOUT_SECONDS,
    DEFAULT_INFRA_NODE_READY_TIMEOUT_SECONDS,
    DEFAULT_INFRA_PLAN_MAX_AGE_HOURS,
    DEFAULT_INFRA_SSH_KEY_PREFIX,
    DEFAULT_K8S_VOLUME_MOVE_COPY_TIMEOUT_SECONDS,
    DEFAULT_LLM_CACHE_ENABLED,
    DEFAULT_LLM_CACHE_MAX_ENTRIES,
    DEFAULT_LLM_CACHE_TTL_SECONDS,
    DEFAULT_MATTERMOST_TEAM,
    DEFAULT_MODELS_DATA_DIR,
    DEFAULT_OLLAMA_EMBEDDING_CLUSTER_URL,
    DEFAULT_OLLAMA_MAX_PARALLEL,
    DEFAULT_OTEL_ENDPOINT,
    DEFAULT_PROJECT_REVIEW_DUE_LIMIT,
    DEFAULT_PROJECT_REVIEW_JOB_DEADLINE_SECONDS,
    DEFAULT_PROJECT_REVIEW_NARRATIVE_MAX_COST_USD,
    DEFAULT_PROJECT_REVIEW_TIMEOUT_SECONDS,
    DEFAULT_QDRANT_TIMEOUT_SECONDS,
    DEFAULT_RAG_CHUNK_OVERLAP,
    DEFAULT_RAG_CHUNK_SIZE,
    DEFAULT_RAG_DATA_DIR,
    DEFAULT_RAG_EMBEDDING_MODEL,
    DEFAULT_RAG_RERANK_CANDIDATES,
    DEFAULT_RAG_RERANK_MODEL,
    DEFAULT_RAG_TOP_K,
    DEFAULT_REPOS_BASE_DIR,
    DEFAULT_RESEARCH_JUDGE_DAILY_TOKEN_LIMIT,
    DEFAULT_RESEARCH_JUDGE_RECORD_LIMIT,
    DEFAULT_RESEARCH_MAX_CANDIDATES_PER_SWEEP,
    DEFAULT_RESEARCH_MAX_REQUESTS_PER_SWEEP,
    DEFAULT_REVIEW_TIMEOUT_SECONDS,
    DEFAULT_REVIEWS_DATA_DIR,
    DEFAULT_ROADMAP_ALTERNATIVES_ADR_CONFLICTS,
    DEFAULT_ROADMAP_ALTERNATIVES_FIRST_PASS_LIMIT,
    DEFAULT_ROADMAP_ALTERNATIVES_INTERVAL_MINUTES,
    DEFAULT_ROADMAP_ALTERNATIVES_INVENTORY_PATHS,
    DEFAULT_ROADMAP_ALTERNATIVES_LIMIT,
    DEFAULT_ROADMAP_ALTERNATIVES_RECHECK_DAYS,
    DEFAULT_ROADMAP_ALTERNATIVES_REFERENCES,
    DEFAULT_ROADMAP_ALTERNATIVES_RETRY_DAYS,
    DEFAULT_ROADMAP_BRAIN_COLLAPSE_DUPLICATES,
    DEFAULT_ROADMAP_BRAIN_DAILY_CAP_USD,
    DEFAULT_ROADMAP_BRAIN_DECISION_K,
    DEFAULT_ROADMAP_BRAIN_DENSE,
    DEFAULT_ROADMAP_BRAIN_DIGEST,
    DEFAULT_ROADMAP_BRAIN_EMBED_TIMEOUT_SECONDS,
    DEFAULT_ROADMAP_BRAIN_ENTRIES_BYTES_MAX,
    DEFAULT_ROADMAP_BRAIN_ENTRIES_OWNER_BYTES_MAX,
    DEFAULT_ROADMAP_BRAIN_ENTRIES_OWNER_MAX,
    DEFAULT_ROADMAP_BRAIN_ENTRIES_REPO_BYTES_MAX,
    DEFAULT_ROADMAP_BRAIN_ENTRIES_REPO_MAX,
    DEFAULT_ROADMAP_BRAIN_ENTRY_MAX_BYTES,
    DEFAULT_ROADMAP_BRAIN_GROUP_BY_FILE,
    DEFAULT_ROADMAP_BRAIN_JOB_DIGEST_MAX_TOKENS,
    DEFAULT_ROADMAP_BRAIN_JOB_HOLDOUT_PERCENT,
    DEFAULT_ROADMAP_BRAIN_JOB_PER_DAY,
    DEFAULT_ROADMAP_BRAIN_JOB_PER_RUN,
    DEFAULT_ROADMAP_BRAIN_JOB_PREPARE_SECONDS,
    DEFAULT_ROADMAP_BRAIN_JOB_PUBLISH_SECONDS,
    DEFAULT_ROADMAP_BRAIN_JOB_WRONG_PER_RUN,
    DEFAULT_ROADMAP_BRAIN_MEMORY_PUSH,
    DEFAULT_ROADMAP_BRAIN_MODE,
    DEFAULT_ROADMAP_BRAIN_PENDING_CURATOR_BYTES_MAX,
    DEFAULT_ROADMAP_BRAIN_PENDING_CURATOR_MAX,
    DEFAULT_ROADMAP_BRAIN_PENDING_JOB_BYTES_MAX,
    DEFAULT_ROADMAP_BRAIN_PENDING_JOB_MAX,
    DEFAULT_ROADMAP_BRAIN_PENDING_JOB_SCOPE_BYTES_MAX,
    DEFAULT_ROADMAP_BRAIN_PENDING_WS_BYTES_MAX,
    DEFAULT_ROADMAP_BRAIN_PENDING_WS_MAX,
    DEFAULT_ROADMAP_BRAIN_PENDING_WS_SCOPE_BYTES_MAX,
    DEFAULT_ROADMAP_BRAIN_SERVER_BUDGET_SECONDS,
    DEFAULT_ROADMAP_BRAIN_SIGNALS,
    DEFAULT_ROADMAP_BRAIN_TIER_TIMEOUT_SECONDS,
    DEFAULT_ROADMAP_BRAIN_TOTAL_BYTES_MAX,
    DEFAULT_ROADMAP_BRAIN_VARIANT_MAX_BYTES,
    DEFAULT_ROADMAP_BRAIN_WEEKLY_AREA_CHECKS,
    DEFAULT_ROADMAP_BRAIN_WEEKLY_CAP_USD,
    DEFAULT_ROADMAP_BRAIN_WEEKLY_ENRICH,
    DEFAULT_ROADMAP_BRAIN_WEEKLY_MODE,
    DEFAULT_ROADMAP_BRAIN_WEEKLY_PROPOSALS,
    DEFAULT_ROADMAP_BRAIN_WS_PER_DAY,
    DEFAULT_ROADMAP_BRANCH_RUNS,
    DEFAULT_ROADMAP_DECISIONS,
    DEFAULT_ROADMAP_DOCS_AUDIT_MODE,
    DEFAULT_ROADMAP_DOCS_AUDIT_PROSE_CLAIM_LIMIT,
    DEFAULT_ROADMAP_ERROR_BUDGET_MODE,
    DEFAULT_ROADMAP_EVALUATE,
    DEFAULT_ROADMAP_EVALUATE_SAMPLE,
    DEFAULT_ROADMAP_FINDING_ISSUES_FINDINGS_LIMIT,
    DEFAULT_ROADMAP_FINDING_ISSUES_ISSUE_LIMIT,
    DEFAULT_ROADMAP_FINDING_ISSUES_WEEKLY_ISSUE_LIMIT,
    DEFAULT_ROADMAP_FIX_CHECKS_MAX_WAIT_MINUTES,
    DEFAULT_ROADMAP_FIX_CHECKS_MODE,
    DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS,
    DEFAULT_ROADMAP_FIX_CONFLICT_HARD_CAP,
    DEFAULT_ROADMAP_FIX_CONFLICT_INTERVAL_MINUTES,
    DEFAULT_ROADMAP_FIX_CONFLICT_MAX_WAIT_MINUTES,
    DEFAULT_ROADMAP_FIX_CONFLICT_MODE,
    DEFAULT_ROADMAP_FIX_CONFLICT_SOFT_CAP,
    DEFAULT_ROADMAP_FIX_CONFLICT_TIER1_MODE,
    DEFAULT_ROADMAP_FIX_CONFLICT_TOKEN_BUDGET,
    DEFAULT_ROADMAP_GRADE_CHECK_MODE,
    DEFAULT_ROADMAP_IMPLEMENT_COMMAND_TIMEOUT_SECONDS,
    DEFAULT_ROADMAP_IMPLEMENT_CONTINUATIONS_PER_ITEM,
    DEFAULT_ROADMAP_IMPLEMENT_DEADLINE_CEILING_SECONDS,
    DEFAULT_ROADMAP_IMPLEMENT_DEADLINE_EXTENSION_SECONDS,
    DEFAULT_ROADMAP_IMPLEMENT_DEADLINE_STALL_SECONDS,
    DEFAULT_ROADMAP_IMPLEMENT_EFFORT,
    DEFAULT_ROADMAP_IMPLEMENT_FILTER,
    DEFAULT_ROADMAP_IMPLEMENT_INTERVAL_MINUTES,
    DEFAULT_ROADMAP_IMPLEMENT_MAX_PARALLEL_JOBS,
    DEFAULT_ROADMAP_IMPLEMENT_MAX_REQUESTS,
    DEFAULT_ROADMAP_IMPLEMENT_MAX_TOOL_CALLS,
    DEFAULT_ROADMAP_IMPLEMENT_REPAIR_ROUNDS,
    DEFAULT_ROADMAP_IMPLEMENT_REQUEST_TIMEOUT_SECONDS,
    DEFAULT_ROADMAP_IMPLEMENT_STEP_TIME_LIMIT_SECONDS,
    DEFAULT_ROADMAP_INBOX_DRAFT_DAYS,
    DEFAULT_ROADMAP_INBOX_WAIT_DAYS,
    DEFAULT_ROADMAP_INCIDENT_BUDGET_USED_PERCENT,
    DEFAULT_ROADMAP_INCIDENT_BURN_RATE,
    DEFAULT_ROADMAP_INCIDENT_BURN_RATE_HOURS,
    DEFAULT_ROADMAP_INCIDENT_CRITICAL_ALERT_MINUTES,
    DEFAULT_ROADMAP_INCIDENT_INTERVAL_MINUTES,
    DEFAULT_ROADMAP_INCIDENT_MIN_EVENTS,
    DEFAULT_ROADMAP_INCIDENT_MODE,
    DEFAULT_ROADMAP_INCIDENT_RED_REQUIRED_CHECK,
    DEFAULT_ROADMAP_INCIDENT_REVERT_ON_MAIN,
    DEFAULT_ROADMAP_INCIDENT_WARNING_ALERT_MINUTES,
    DEFAULT_ROADMAP_INTAKE_BACKOFF_S,
    DEFAULT_ROADMAP_INTAKE_CALL_TIMEOUT_S,
    DEFAULT_ROADMAP_INTAKE_INTERVAL_MINUTES,
    DEFAULT_ROADMAP_INTAKE_MAX_ATTEMPTS,
    DEFAULT_ROADMAP_INTAKE_TOTAL_TIMEOUT_S,
    DEFAULT_ROADMAP_JOB_TOOLSET,
    DEFAULT_ROADMAP_MCP_TIMEOUT_SECONDS,
    DEFAULT_ROADMAP_MODEL_JOBS,
    DEFAULT_ROADMAP_OPEN_INTERVAL_MINUTES,
    DEFAULT_ROADMAP_OPEN_MODE,
    DEFAULT_ROADMAP_PAGES_HEALTH_MODE,
    DEFAULT_ROADMAP_PREMISE_MODE,
    DEFAULT_ROADMAP_PROJECT_REVIEW_ALERT_MINUTES,
    DEFAULT_ROADMAP_PROJECT_REVIEW_BUDGET_USED_PERCENT,
    DEFAULT_ROADMAP_PROJECT_REVIEW_BURN_RATE_HOURS,
    DEFAULT_ROADMAP_PROJECT_REVIEW_BURN_RATE_TRIGGER,
    DEFAULT_ROADMAP_PROJECT_REVIEW_MIN_EVENTS,
    DEFAULT_ROADMAP_PROJECT_REVIEW_REVERT_ON_MAIN,
    DEFAULT_ROADMAP_REFINE_INTERVAL_MINUTES,
    DEFAULT_ROADMAP_RELEASE_CHECK_MODE,
    DEFAULT_ROADMAP_RENOVATE_REPAIR_MAX_OPEN,
    DEFAULT_ROADMAP_RENOVATE_REPAIR_MAX_PER_DAY,
    DEFAULT_ROADMAP_RENOVATE_REPAIR_MODE,
    DEFAULT_ROADMAP_RENOVATE_REPAIR_WAIT_HOURS,
    DEFAULT_ROADMAP_RESEARCH_ANSWER_EXPIRY_DAYS,
    DEFAULT_ROADMAP_RESEARCH_MAX_CALLS_PER_RUN,
    DEFAULT_ROADMAP_RESOLVE_LIMIT,
    DEFAULT_ROADMAP_RESOLVE_MAX_QUESTIONS,
    DEFAULT_ROADMAP_RESOLVE_MAX_TOKENS,
    DEFAULT_ROADMAP_RESOLVE_MAX_TOOL_CALLS,
    DEFAULT_ROADMAP_RESOLVE_MODE,
    DEFAULT_ROADMAP_RESOLVE_RUN_CAP_USD,
    DEFAULT_ROADMAP_REVIEW_INFRA_WAIT_HOURS,
    DEFAULT_ROADMAP_REVIEW_MODE,
    DEFAULT_ROADMAP_REVIEW_ROUNDS,
    DEFAULT_ROADMAP_REVIEW_TOKEN_BUDGET,
    DEFAULT_ROADMAP_SKIP_AUTHORS,
    DEFAULT_ROADMAP_SPLIT_MODE,
    DEFAULT_ROADMAP_STAGE_ENGINE,
    DEFAULT_ROADMAP_STAGE_ENGINE_SHARE,
    DEFAULT_ROADMAP_STAGE_FILTER,
    DEFAULT_ROADMAP_STAGE_INTERVAL_MINUTES,
    DEFAULT_ROADMAP_STAGE_JOBS,
    DEFAULT_ROADMAP_STAGE_LIMIT,
    DEFAULT_ROADMAP_STAGE_PLAN_DEFECT_LIMIT,
    DEFAULT_ROADMAP_STAGE_PLANNED_LIMIT,
    DEFAULT_ROADMAP_STAGE_TIME_BUDGET_SECONDS,
    DEFAULT_ROADMAP_STALL_HOURS,
    DEFAULT_ROADMAP_TASK_ALERTS_MAX_RUNS_PER_DAY,
    DEFAULT_ROADMAP_TASK_ALERTS_MODE,
    DEFAULT_ROADMAP_TASK_ALERTS_TIME_LIMIT_MINUTES,
    DEFAULT_ROADMAP_TASK_ALERTS_TOKEN_BUDGET,
    DEFAULT_ROADMAP_TASK_MAX_ACTIONS,
    DEFAULT_ROADMAP_TASK_MAX_SEARCH_QUERIES,
    DEFAULT_ROADMAP_TASK_MODE,
    DEFAULT_ROADMAP_TASK_PAGE_FETCH_MAX,
    DEFAULT_ROADMAP_TASK_READ_MAX_CHARS,
    DEFAULT_ROADMAP_TASK_TIME_LIMIT_MINUTES,
    DEFAULT_ROADMAP_TASK_TOKEN_BUDGET,
    DEFAULT_ROADMAP_USAGE_ERRORS_MODE,
    DEFAULT_ROADMAP_VERDICT_PARTIAL_SCORE,
    DEFAULT_RUNS_DATA_DIR,
    DEFAULT_SAMPLES_DATA_DIR,
    DEFAULT_SANDBOX_EXCLUDE_HOME,
    DEFAULT_SEARCH_LANGUAGE,
    DEFAULT_SEARCH_PROVIDERS,
    DEFAULT_SERVICE_GITHUB_CONTENT_REQUESTS_PER_HOUR,
    DEFAULT_SERVICE_GITHUB_CONTENT_REQUESTS_PER_MINUTE,
    DEFAULT_SERVICE_GITHUB_REQUESTS_PER_HOUR,
    DEFAULT_SERVICE_MAX_FAILED_ROUNDS,
    DEFAULT_SERVICE_MODEL_CALL_CONCURRENCY,
    DEFAULT_SERVICE_MODEL_CALL_CONCURRENCY_HOSTED,
    DEFAULT_SERVICE_MODEL_CALL_SLOT_TIMEOUT_SECONDS,
    DEFAULT_SERVICE_WEBHOOK_URL,
    DEFAULT_SSH_KEY_DIR,
    DEFAULT_SSH_KEY_PREFIX,
    DEFAULT_SSH_ROTATION_DAYS,
    DEFAULT_STORE_REGION,
    DEFAULT_STORE_REQUEST_TIMEOUT_SECONDS,
    DEFAULT_THREAT_INTEL_CACHE_TTL_SECONDS,
    DEFAULT_TLS_DATA_DIR,
    DEFAULT_VALKEY_CACHE_CONNECT_TIMEOUT_SECONDS,
    DEFAULT_VALKEY_TIMEOUT_SECONDS,
    DEFAULT_WORKSPACE_FILE,
    VALID_EVALUATE_MODES,
    AlertRunMode,
    BrainDigestMode,
    DecisionMode,
    EvaluateMode,
    JobToolset,
    RowMode,
    SearchProviderName,
    StageEngineMode,
)
from devops_cli.config.env import (
    ENV_OTEL_EXPORTER_OTLP_ENDPOINT,
    Variable,
    keyring_names,
    secret_keys,
    setting_variables,
)
from devops_cli.config.os_keyring import store_keyring_secret
from devops_cli.config.yaml_errors import load_yaml, parse_config_yaml
from devops_cli.core.dns_names import OptionalConfiguredDomain
from devops_cli.core.untrusted_trees import reads_untrusted_trees
from devops_cli.exceptions import ConfigurationError
from devops_cli.exceptions.validation import ValidationError as DevOpsValidationError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.infra.access import AgentAccess
from devops_cli.lang import ERRORS
from devops_cli.roadmap.stage.stage_filter import split_filter_entry
from devops_cli.tf.access import (
    TF_AGENT_ACCESS_KEY,
    TFAccessLevel,
    is_github_stack_path,
    normalize_stack_path,
)
from devops_cli.valkey.endpoint import ValkeyEndpoint, parse_valkey_url

if typing.TYPE_CHECKING:
    from pydantic.fields import FieldInfo

    from devops_cli.models.config import ConfigKeyRemoval

logger = logging.getLogger(__name__)

_SECRET_FIELDS: frozenset[str] = secret_keys()
_KEYRING_KEYS: dict[str, str] = keyring_names()
# The options that still decide telemetry when the rest of the settings cannot load (#956).
_TELEMETRY_ENV_OPTIONS: tuple[str, ...] = ("telemetry.enabled", "telemetry.endpoint")


_HTTP_URL_ADAPTER = TypeAdapter(AnyHttpUrl)


def _validate_http_url(v: str) -> str:
    """Validate HTTP(S) URL preserving exact string representation and checking httpx2 origin."""
    parsed = _HTTP_URL_ADAPTER.validate_python(v)
    try:
        raw_url = httpx2.URL(v)
        parsed_url = httpx2.URL(str(parsed))
        if raw_url.origin != parsed_url.origin:
            raise ConfigurationError("httpx2 would send this URL to a different host or port")
    except httpx2.InvalidURL as exc:
        raise ConfigurationError("httpx2 cannot parse this URL") from exc
    return v


def _validate_service_url(v: str) -> str:
    """Validate cluster service URL (k8s://, k8s+https://) or HTTP(S) URL."""
    from devops_cli.k8s.service_proxy import ServiceAddressError, is_service_url, parse_service_url

    if is_service_url(v):
        try:
            parse_service_url(v)
        except ServiceAddressError as exc:
            raise ConfigurationError(str(exc)) from exc
        return v
    return _validate_http_url(v)


HttpUrlStr = Annotated[
    str, StringConstraints(strip_whitespace=True), AfterValidator(_validate_http_url)
]
_WS_URL_ADAPTER = TypeAdapter(
    Annotated[AnyUrl, UrlConstraints(allowed_schemes=["ws"], host_required=True)]
)


def _validate_ws_url(v: str) -> str:
    """Validate a `ws://` URL with a host, preserving its exact string."""
    _WS_URL_ADAPTER.validate_python(v)
    return v


WsUrlStr = Annotated[
    str, StringConstraints(strip_whitespace=True), AfterValidator(_validate_ws_url)
]
ServiceUrlStr = Annotated[
    str, StringConstraints(strip_whitespace=True), AfterValidator(_validate_service_url)
]


def _validate_gitea_url(v: str) -> str:
    """Validate Gitea URL: must be an HTTPS URL with no path."""
    try:
        parsed = httpx2.URL(v)
    except Exception as exc:
        raise ConfigurationError("gitea.url is not a valid URL") from exc
    if parsed.scheme != "https":
        raise ConfigurationError("gitea.url must use https scheme")
    if parsed.path and parsed.path != "/":
        raise ConfigurationError("gitea.url must have no path")
    return str(parsed).rstrip("/")


GiteaUrlStr = Annotated[
    str, StringConstraints(strip_whitespace=True), AfterValidator(_validate_gitea_url)
]


def _validate_brain_url(v: str) -> str:
    """Validate the URL of the brain endpoint. The bearer token goes to this URL, so it is HTTPS, or
    HTTP to a loopback address, and it carries no credential, query or fragment."""
    from devops_cli.core.validation import is_loopback_host

    parsed = httpx2.URL(_validate_http_url(v))
    if parsed.scheme != "https" and not is_loopback_host(parsed.host):
        raise ConfigurationError(
            "roadmap.brain.url must use https, or http to a loopback address: the token goes to it"
        )
    if parsed.userinfo or parsed.query or parsed.fragment:
        raise ConfigurationError("roadmap.brain.url must have no user, query or fragment")
    return v


BrainUrlStr = Annotated[
    str, StringConstraints(strip_whitespace=True), AfterValidator(_validate_brain_url)
]
# A Kubernetes namespace name, an RFC 1123 label: it holds only a-z, 0-9 and -, so it cannot
# change a regular expression or end a quoted PromQL value.
NamespaceStr = Annotated[str, StringConstraints(pattern=CONST_K8S_LABEL_RE.pattern)]


def _json_mapping(value: Any, key: str, entries: str) -> Any:
    """The mapping of the setting `key` from the JSON object that a variable or `devops config set`
    gives as text. `entries` names what the object maps, for the refusal of any other text."""
    if not isinstance(value, str):
        return value
    refusal = f"{key} must be a JSON object of {entries}"
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as exc:
        raise ConfigurationError(f"{refusal}: {exc.msg}") from exc
    if not isinstance(parsed, dict):
        raise ConfigurationError(refusal)
    return parsed


def _is_list_annotation(annotation: Any) -> bool:
    """Report whether annotation represents a list or optional list type."""
    origin = typing.get_origin(annotation)
    if origin is list:
        return True
    if origin in (typing.Union, types.UnionType):
        return any(typing.get_origin(arg) is list for arg in typing.get_args(annotation))
    return False


def _format_validation_error(exc: ValidationError, prefix: tuple[str, ...] = ()) -> str:
    """Format the first validation error as '<dotted.key>: <reason>'."""
    errors = exc.errors(include_url=False, include_input=False)
    if not errors:
        return str(exc)
    first = errors[0]
    loc = prefix + tuple(str(p) for p in first.get("loc", ()))
    msg = first.get("msg", "invalid value")
    if msg.startswith("Value error, "):
        msg = msg[len("Value error, ") :]
    key_str = ".".join(loc)
    return f"{key_str}: {msg}" if key_str else msg


def _check_repository_names(values: list[str], field: str) -> list[str]:
    """Each entry of the setting `field` is `owner/name` (`RepoRef`)."""
    for entry in values:
        try:
            RepoRef(entry)
        except DevOpsValidationError as exc:
            raise DevOpsValidationError(
                f"Invalid repository '{entry[:80]}' in {field}: expected owner/name.",
                field=field,
            ) from exc
    return values


class GitHubConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    default_org: Annotated[str | None, Variable()] = Field(
        default=None, description="Default GitHub organization"
    )
    template_repository: Annotated[str, Variable()] = Field(
        default=DEFAULT_GITHUB_TEMPLATE_REPOSITORY,
        pattern=r"^[\w.-]+/[\w.-]+$",
        description="owner/name of the repository that holds the Copier template that "
        "`devops repos onboard` renders",
    )
    leaf_repositories: Annotated[list[str], Variable()] = Field(
        default_factory=list,
        description=(
            "GitHub repositories (`owner/name`) that take no template file: `devops repos onboard` "
            "opens no template pull request there"
        ),
    )

    @field_validator("leaf_repositories")
    @classmethod
    def _validate_leaf_repositories(cls, value: list[str]) -> list[str]:
        return _check_repository_names(value, "github.leaf_repositories")


class SSHConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    key_dir: Annotated[Path, Variable()] = Field(
        default=DEFAULT_SSH_KEY_DIR, description="Directory for SSH key pairs"
    )
    key_prefix: Annotated[str | None, Variable()] = Field(
        default=DEFAULT_SSH_KEY_PREFIX,
        description="Prefix for generated SSH keys (defaults to devcontainer name or basename pwd)",
    )
    rotation_days: Annotated[int, Variable()] = Field(
        description="SSH key rotation interval in days", default=DEFAULT_SSH_ROTATION_DAYS, gt=0
    )


class ReposConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    base_dir: Annotated[Path, Variable()] = Field(
        default=DEFAULT_REPOS_BASE_DIR, description="Base directory for cloned repositories"
    )


class WorkspaceConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    file: Annotated[Path, Variable()] = Field(
        default=DEFAULT_WORKSPACE_FILE, description="Path to VS Code workspace file"
    )


class GrafanaConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    url: Annotated[ServiceUrlStr | None, Variable()] = Field(
        default=None, description="Grafana service URL"
    )


class PrometheusConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    url: Annotated[ServiceUrlStr | None, Variable()] = Field(
        default=None, description="Prometheus service URL"
    )


class ArgoCDConfig(BaseModel):
    """Argo CD's server, and the GitHub App that its GitHub notifier acts as (#2000).

    The App's private key is the managed credential `argocd.github_app_private_key`. The push
    writes the two IDs and the key to Secret `argocd/argocd-notifications-secret`.
    """

    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    url: Annotated[ServiceUrlStr | None, Variable()] = Field(
        default=None, description="ArgoCD service URL"
    )
    github_app_id: Annotated[int | None, Variable()] = Field(
        default=None,
        gt=0,
        description="ID of the GitHub App that Argo CD's GitHub notifier acts as",
    )
    github_app_installation_id: Annotated[int | None, Variable()] = Field(
        default=None,
        gt=0,
        description="ID of the installation of Argo CD's notifier App on the managed repositories",
    )
    root_applications: Annotated[list[str], Variable()] = Field(
        default_factory=lambda: list(DEFAULT_ARGOCD_ROOT_APPLICATIONS),
        min_length=1,
        description="The Argo CD Applications that sync the other Applications (app of apps), the outer one first. A volume move pauses them before the Applications of the claim, and the last one is the Application that 'devops argo cd gitops watch' and 'sync' sync when no --app-name is given",
    )


class RenovateConfig(BaseModel):
    """The GitHub App that self-hosted Renovate acts as (#4893, #4897).

    The App's private key is the managed credential `renovate.github_app_private_key`.
    `devops gh app-token --app renovate` reads the three, and the init container of the Renovate
    CronJob gets them as variables from Secret `devops/renovate`.
    """

    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    # GitHub takes the App ID or the App's Client ID as the issuer of the App's JWT, so the setting
    # keeps the value as given: a number, or a Client ID such as `Iv23li...`.
    github_app_id: Annotated[
        Annotated[int, Field(gt=0)] | Annotated[str, Field(min_length=1)] | None, Variable()
    ] = Field(
        default=None,
        description="App ID or Client ID of the GitHub App that self-hosted Renovate acts as. "
        "GitHub takes either one as the issuer of the App's JWT",
    )
    github_app_installation_id: Annotated[int | None, Variable()] = Field(
        default=None,
        gt=0,
        description="ID of the installation of the Renovate App on the Service repositories",
    )


class GiteaConfig(BaseModel):
    """The Gitea forge configuration (#1090, #5131)."""

    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    applications: Annotated[list[str], Variable()] = Field(
        default_factory=lambda: list(DEFAULT_GITEA_APPLICATIONS),
        description="The Argo CD Applications of the Gitea stack, which 'devops k8s doctor --stack gitea' checks",
    )
    url: Annotated[GiteaUrlStr | None, Variable()] = Field(
        default=None,
        description="The HTTPS URL of the Gitea instance (with no path)",
    )
    username: Annotated[str | None, Variable()] = Field(
        default=None,
        description="The Gitea user login associated with gitea.token",
    )
    github_branches: Annotated[list[str], Variable()] = Field(
        default_factory=lambda: list(DEFAULT_GITEA_GITHUB_BRANCHES),
        description="The GitHub branch patterns mirrored to Gitea",
    )
    extra_checkouts: Annotated[list[str], Variable()] = Field(
        default_factory=list,
        description="Extra git checkouts outside repos/ carrying a gitea remote",
    )
    argocd_username: Annotated[str, Variable()] = Field(
        default="argocd",
        description="The Gitea user login that Argo CD uses to read repositories",
    )


class MattermostConfig(BaseModel):
    """The Mattermost server of the cluster (#5131)."""

    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    team: Annotated[str, Variable()] = Field(
        default=DEFAULT_MATTERMOST_TEAM,
        min_length=1,
        description="The Mattermost team that 'devops k8s bootstrap-mattermost' makes or reuses when no --team is given",
    )


class QdrantConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    url: Annotated[ServiceUrlStr | None, Variable()] = Field(
        default=None, description="Qdrant vector database server URL"
    )
    collection_prefix: Annotated[str, Variable()] = Field(
        default="devops", description="Prefix for Qdrant collection names"
    )
    api_key: str | None = None
    timeout: Annotated[float, Variable()] = Field(
        default=DEFAULT_QDRANT_TIMEOUT_SECONDS,
        gt=0,
        allow_inf_nan=False,
        description=(
            "Seconds each Qdrant request waits per attempt: RAG searches, and indexing's "
            "upserts and deletes, which share the client"
        ),
    )


class OpenWebUIConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    url: ServiceUrlStr | None = None


class ValkeyConfig(BaseModel):
    """The Valkey that the caches, the dashboard and `devops valkey` use.

    `url` is checked when a client reads `endpoint`, not when the settings load, so a URL that is
    not valid stops only the Valkey commands. A file that still holds the removed `host`, `port`
    and `db` keys loads, and the next save drops them.
    """

    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    url: Annotated[str | None, Variable()] = Field(
        default=None,
        description=(
            "The Valkey endpoint, such as `valkeys://example.com:6380/0`: the scheme, the host, the "
            "port and the database. The scheme `valkeys` connects over TLS and checks the "
            "certificate against the host. The scheme `valkey` connects in plaintext. The URL holds "
            "no password: `valkey.password` is in the OS keyring"
        ),
    )
    password: str | None = None
    username: Annotated[str | None, Variable(segment="user")] = Field(
        default=None,
        description="The ACL user that a Valkey client sends, such as `sweep`, `brain`, `agent` or `metrics`; an empty value sends no user and keeps the default user",
    )
    timeout: Annotated[float, Variable()] = Field(
        description=f"Valkey network socket connection/read timeout in seconds; the shared cache of embeddings, threat intel and library symbols waits at most {DEFAULT_VALKEY_CACHE_CONNECT_TIMEOUT_SECONDS} s for a connection (default: {DEFAULT_VALKEY_TIMEOUT_SECONDS})",
        default=DEFAULT_VALKEY_TIMEOUT_SECONDS,
        gt=0,
        allow_inf_nan=False,
    )
    threat_intel_ttl: int = Field(default=DEFAULT_THREAT_INTEL_CACHE_TTL_SECONDS, gt=0)

    @property
    def endpoint(self) -> ValkeyEndpoint:
        """The endpoint of `url`, or `ConfigurationError` naming `valkey.url` when unset or empty."""
        if not self.url:
            raise ConfigurationError(
                "valkey.url is not set. `devops k8s configure-urls` or "
                "`devops config set valkey.url` writes it.",
                key="valkey.url",
            )
        return parse_valkey_url(
            self.url,
            setting="valkey.url",
            written_by="`devops k8s configure-urls` or `devops config set valkey.url`",
        )


class LokiConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    url: Annotated[HttpUrlStr | None, Variable()] = Field(
        default=None,
        description="Loki service endpoint that telemetry and log commands dial (#5481)",
    )


class TempoConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    url: ServiceUrlStr | None = None


class PyroscopeConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    url: ServiceUrlStr | None = None


class TelemetryConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    enabled: Annotated[bool, Variable()] = Field(
        default=True, description="Export OpenTelemetry traces and metrics"
    )
    # Unset rather than the built-in endpoint, so OpenTelemetry's own variable can name the
    # collector when devops-cli's configuration does not.
    endpoint: Annotated[HttpUrlStr | None, Variable()] = Field(
        default=None,
        description="OpenTelemetry collector that traces and metrics go to; unset, "
        f"`{ENV_OTEL_EXPORTER_OTLP_ENDPOINT}` names it, else `{DEFAULT_OTEL_ENDPOINT}`",
    )
    # Opt-In in the OpenTelemetry semantic conventions: `devops uv run` and `devops gh api` pass
    # the arguments of a person on, and the secret mask does not find every credential (#2025).
    capture_command_args: bool = Field(
        default=False,
        description="Record the arguments of each program that devops-cli runs in "
        "`process.command_args` on its subprocess span, each argument through the secret mask. "
        "Off by default: an argument can be a credential that the mask does not find",
    )
    capture_llm_content: Annotated[bool, Variable()] = Field(
        default=False,
        description="Record LLM prompt and reply text in OpenTelemetry and Logfire telemetry spans. "
        "Off by default to prevent exposure of sensitive data",
    )
    usage_ledger: Annotated[bool, Variable()] = Field(
        default=True,
        description="Add each usage error of the CLI, by kind and names and with no argument "
        "value, as one line to `usage-errors.jsonl` under the user data root",
    )
    usage_errors_min_count: int = Field(
        default=5,
        ge=1,
        description="Minimum usage errors in a group before `devops telemetry usage-errors` marks "
        "the row as a proposal candidate",
    )
    usage_errors_min_days: int = Field(
        default=3,
        ge=1,
        description="Minimum distinct UTC days in a group before `devops telemetry usage-errors` "
        "marks the row as a proposal candidate",
    )
    logfire: bool = False


class SandboxConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    exclude_home_dir: Annotated[bool, Variable()] = Field(
        default=DEFAULT_SANDBOX_EXCLUDE_HOME,
        description="Exclude user home directory entirely from sandbox access (/home/**/* and ~/**/*)",
    )


class KubernetesConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    context: Annotated[str, Variable()] = Field(
        default="minikube",
        description="Active Kubernetes cluster context name (e.g. minikube, docker-desktop, kind-cluster, or cloud context)",
    )
    domain: Annotated[OptionalConfiguredDomain, Variable()] = Field(
        default=None,
        description="Base domain name for homelab ingress routes and tunnel services (e.g. example.com)",
    )
    tunnel_host: Annotated[OptionalConfiguredDomain, Variable()] = Field(
        default=None,
        description="Hostname of the Kubernetes API route through the Cloudflare tunnel, which 'devops k8s tunnel start' forwards to a local port (e.g. k8s.example.com)",
    )
    addressing: str | None = Field(
        default=None,
        description="Default addressing mode for cluster services: nodeport, proxy, or fqdn.",
    )
    volume_move_copy_timeout_seconds: Annotated[float, Variable()] = Field(
        default=DEFAULT_K8S_VOLUME_MOVE_COPY_TIMEOUT_SECONDS,
        gt=0,
        description=(
            "Time bound in seconds for the step 5 pv-migrate copy during 'devops k8s volume move'."
        ),
    )


class CloudflareAccessConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    allowed_emails: Annotated[list[str], Variable()] = Field(
        default_factory=list,
        description="List of email addresses permitted to authenticate through Cloudflare Access",
    )
    bypass_ips: Annotated[list[str], Variable()] = Field(
        default_factory=list,
        description="List of public IP addresses or CIDR blocks permitted to bypass Cloudflare Access authentication",
    )
    public_ip_bypass: Annotated[str | None, Variable()] = Field(
        default=None,
        description="Homelab public IP address or CIDR block permitted to bypass Cloudflare Access authentication",
    )
    application_name: Annotated[str, Variable()] = Field(
        default=DEFAULT_CLOUDFLARE_ACCESS_APPLICATION_NAME,
        min_length=1,
        description="The name that 'devops cloudflare access apps sync' gives a new Access application. The sync finds an existing application by its domain",
    )
    allow_policy_name: Annotated[str, Variable()] = Field(
        default=DEFAULT_CLOUDFLARE_ACCESS_ALLOW_POLICY_NAME,
        min_length=1,
        description="The name of the Access policy that allows the authorized emails. The sync finds the policy by this name",
    )
    bypass_policy_name: Annotated[str, Variable()] = Field(
        default=DEFAULT_CLOUDFLARE_ACCESS_BYPASS_POLICY_NAME,
        min_length=1,
        description="The name of the Access policy that lets the public IP addresses bypass the login. The sync finds the policy by this name",
    )


class CloudflareConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    domain: Annotated[OptionalConfiguredDomain, Variable()] = Field(
        default=None,
        description="Root or zone domain name managed in Cloudflare (e.g. example.com)",
    )
    tunnel: Annotated[str | None, Variable()] = Field(
        default=None,
        description="Cloudflare tunnel name or identifier (e.g. homelab)",
    )
    account_id: Annotated[str | None, Variable()] = Field(
        default=None,
        description="Cloudflare Account ID",
    )
    zone_id: Annotated[str | None, Variable()] = Field(
        default=None,
        description="Cloudflare Zone ID",
    )
    public_ip_bypass: Annotated[str | None, Variable()] = Field(
        default=None,
        description="Homelab public IP address or CIDR block permitted to bypass Cloudflare Access authentication",
    )
    access: CloudflareAccessConfig = Field(
        default_factory=CloudflareAccessConfig,
        description="Cloudflare Zero Trust Access application and policy configuration",
    )


class AIRAGConfig(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)
    enabled: Annotated[bool, Variable()] = Field(
        default=True,
        description="Retrieve related code and documents from the Qdrant index for AI tasks",
    )
    top_k: Annotated[int, Variable()] = Field(
        description="Number of results that a RAG retrieval returns",
        default=DEFAULT_RAG_TOP_K,
        gt=0,
    )
    chunk_size: int = Field(
        description="Maximum size in tokens (count_chunk_tokens) of a RAG line-window chunk",
        default=DEFAULT_RAG_CHUNK_SIZE,
        gt=0,
    )
    chunk_overlap: int = Field(
        description="Overlap size in tokens (count_chunk_tokens) between consecutive RAG line-window chunks",
        default=DEFAULT_RAG_CHUNK_OVERLAP,
        ge=0,
    )
    rerank_model: Annotated[str, Variable()] = Field(
        description="Cross-encoder model name sent to the AI gateway /v1/rerank endpoint",
        default=DEFAULT_RAG_RERANK_MODEL,
    )
    rerank_candidates: Annotated[int, Variable()] = Field(
        description="Maximum number of fused RAG candidates sent to the gateway cross-encoder reranker",
        default=DEFAULT_RAG_RERANK_CANDIDATES,
        gt=0,
    )


class AICacheConfig(BaseModel):
    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    enabled: bool = DEFAULT_LLM_CACHE_ENABLED
    ttl_seconds: int = Field(default=DEFAULT_LLM_CACHE_TTL_SECONDS, gt=0)
    max_entries: int = Field(default=DEFAULT_LLM_CACHE_MAX_ENTRIES, gt=0)
    append_cache: bool = False


# The reasoning effort levels of a gateway chat model: the members of
# `openai.types.shared.ReasoningEffort` in the `openai` SDK that the bridge casts the setting to.
# `tests/config/test_reasoning_effort.py` fails when the two sets differ (#9465).
AIReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"]


class AITaskOverride(BaseModel):
    """Per-task model/server override; unset fields fall back to the parent AIConfig."""

    model_config = ConfigDict(
        extra="forbid", frozen=False, validate_assignment=True, hide_input_in_errors=True
    )
    provider: str | None = Field(
        default=None, description="AI provider of this task, in place of `ai.provider`"
    )
    model: str | None = Field(
        default=None, description="AI model of this task, in place of `ai.model`"
    )
    reasoning_effort: AIReasoningEffort | None = Field(
        default=None, description="Reasoning effort of this task, in place of `ai.reasoning_effort`"
    )
    supports_reasoning: bool | None = None
    use_model_sampling: bool | None = Field(
        default=None,
        description="Leave sampling parameters to the model. When true, requests carry neither temperature, top_p nor seed.",
    )
    temperature: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    top_p: float | None = Field(default=None, ge=0.0, le=1.0, allow_inf_nan=False)
    context_window: int | None = Field(
        default=None,
        gt=0,
        description="Context window of this task in tokens, in place of `ai.context_window`",
    )
    num_ctx: int | None = Field(default=None, gt=0)
    max_tokens: int | None = Field(
        default=None,
        gt=0,
        description="Limit of the reply of this task in tokens, in place of `ai.max_tokens`",
    )
    ollama_urls: list[HttpUrlStr] | None = Field(
        default=None, description="Ollama service URLs of this task, in place of `ai.ollama_urls`"
    )
    ollama_max_parallel: int | None = Field(default=None, gt=0)
    api_base_url: HttpUrlStr | None = None
    max_retries: int | None = Field(default=None, ge=0)
    timeout: float | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
        description=(
            "Seconds this task's requests wait for the next data of their reply, in place of "
            "`ai.timeout`"
        ),
    )


class AIEmbeddingTaskOverride(AITaskOverride):
    """The embedding task's override. Its model is the embedding model until a source sets another,
    so a variable or a config file that sets only another field of the task keeps it."""

    model: str | None = Field(
        default=DEFAULT_RAG_EMBEDDING_MODEL,
        description="AI model of this task, in place of `ai.model`",
    )


class AIImplementTaskOverride(AITaskOverride):
    """The implement task's override (#2664). Its model is the coder route and its window is the
    window of that route, until a source sets another, so a config file that sets only another
    field of the task keeps both."""

    model: str | None = Field(
        default=DEFAULT_AI_IMPLEMENT_MODEL,
        description="AI model of this task, in place of `ai.model`",
    )
    context_window: int | None = Field(
        default=DEFAULT_AI_IMPLEMENT_CONTEXT_WINDOW,
        gt=0,
        description="Context window of this task in tokens, in place of `ai.context_window`",
    )


class AIFixChecksTaskOverride(AITaskOverride):
    """The task of the model fix of `devops roadmap step fix-checks` (#5971). The fix runs a step of
    the implement job, so the task has the window of the implement task until a source sets
    another. Its model is the model of `ai` until a source sets one."""

    context_window: int | None = Field(
        default=DEFAULT_AI_IMPLEMENT_CONTEXT_WINDOW,
        gt=0,
        description="Context window of this task in tokens, in place of `ai.context_window`",
    )


class AIReviewTaskOverride(AITaskOverride):
    """The task of the model of `devops roadmap step review` (#5969): whether the diff of a bot
    pull request does what its plan and its issue ask. A new job starts on DeepSeek through the
    gateway (owner rule of 2026-11-16), so the task has that model and its window until a source
    sets another."""

    model: str | None = Field(
        default=DEFAULT_AI_REVIEW_MODEL,
        description="AI model of this task, in place of `ai.model`",
    )
    context_window: int | None = Field(
        default=DEFAULT_AI_REVIEW_CONTEXT_WINDOW,
        gt=0,
        description="Context window of this task in tokens, in place of `ai.context_window`",
    )
    reasoning_effort: AIReasoningEffort | None = Field(
        default=DEFAULT_AI_REVIEW_REASONING_EFFORT,
        description="Reasoning effort of this task, in place of `ai.reasoning_effort`",
    )


class AIReviewDefectsTaskOverride(AIReviewTaskOverride):
    """The task of the reviewer of defects of `devops roadmap step review` (#5521). It has the
    model of the first reviewer: on 14 past changes with a known defect, DeepSeek named 6 and the
    local Qwen model named none."""


class AIBrainReviewTaskOverride(AIReviewTaskOverride):
    """The task of the review of the project brain (#11723). It has the model, the window and the
    effort of `review`, and a reply limit of its own."""

    max_tokens: int | None = Field(
        default=DEFAULT_AI_BRAIN_REVIEW_MAX_TOKENS,
        gt=0,
        description="Limit of the reply of this task in tokens, in place of `ai.max_tokens`",
    )


class AITaskJobOverride(AITaskOverride):
    """The task of the agent of the task job (#11368), which works one `type/task` item. It has the
    model, the window and the reply limit of refine until a source sets another."""

    model: str | None = Field(
        default=DEFAULT_AI_TASK_JOB_MODEL,
        description="AI model of this task, in place of `ai.model`",
    )
    context_window: int | None = Field(
        default=DEFAULT_AI_TASK_JOB_CONTEXT_WINDOW,
        gt=0,
        description="Context window of this task in tokens, in place of `ai.context_window`",
    )
    max_tokens: int | None = Field(
        default=DEFAULT_AI_TASK_JOB_MAX_TOKENS,
        gt=0,
        description="Limit of the reply of this task in tokens, in place of `ai.max_tokens`",
    )
    reasoning_effort: AIReasoningEffort | None = Field(
        default=DEFAULT_AI_TASK_JOB_REASONING_EFFORT,
        description="Reasoning effort of this task, in place of `ai.reasoning_effort`",
    )


# The fields of a task that a variable sets, such as `DEVOPS_CLI_AI_TASK_CHAT_MODEL`.
_TASK_VARIABLES: tuple[str, ...] = ("provider", "model", "reasoning_effort", "ollama_urls")

# The size fields of a task that a variable sets, for the tasks that plan and check a change (#4225).
_TASK_WINDOW_VARIABLES: tuple[str, ...] = ("context_window", "max_tokens")


# The task of one model role of a roadmap job (#5903): each variable of the task, as for `stage`.
_JobTask = Annotated[AITaskOverride, Variable(fields=(*_TASK_VARIABLES, *_TASK_WINDOW_VARIABLES))]


class AITasksConfig(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=False, validate_assignment=True, hide_input_in_errors=True
    )
    chat: Annotated[AITaskOverride, Variable(fields=_TASK_VARIABLES)] = AITaskOverride()
    metadata: Annotated[AITaskOverride, Variable(fields=_TASK_VARIABLES)] = Field(
        default_factory=AITaskOverride,
        description="The task of `analyze --enhanced` and `ai agents`",
    )
    analysis: Annotated[
        AITaskOverride, Variable(fields=(*_TASK_VARIABLES, *_TASK_WINDOW_VARIABLES))
    ] = Field(
        default_factory=AITaskOverride,
        description="The task of `devops review` and of `devops ai agent-audit`. No roadmap job reads it",
    )
    verification: Annotated[AITaskOverride, Variable(fields=_TASK_WINDOW_VARIABLES)] = Field(
        default_factory=AITaskOverride,
        description="The verification model of the review profile. No roadmap job reads it",
    )
    compose: Annotated[AITaskOverride, Variable(fields=_TASK_VARIABLES)] = AITaskOverride()
    embedding: Annotated[
        AIEmbeddingTaskOverride, Variable(fields=(*_TASK_VARIABLES, "timeout"))
    ] = AIEmbeddingTaskOverride()
    implement: AIImplementTaskOverride = Field(
        default_factory=AIImplementTaskOverride,
        description="The task of `devops roadmap implement`: one step of a staged change",
    )
    triage: AITaskOverride = Field(
        default_factory=AITaskOverride,
        description="An old task that no command reads. The task `intake` has the model of intake",
    )
    # Each model role of a roadmap job has a task of its own, so a model trial moves one job
    # (#5903). A field that a task leaves unset takes the value of `ai`, never of another task.
    intake: _JobTask = Field(
        default_factory=AITaskOverride,
        description="The task of roadmap intake and of `devops roadmap eval intake` and `eval jev`",
    )
    refine: _JobTask = Field(
        default_factory=AITaskOverride,
        description="The task of the refine job: the proposal and the investigation of an item",
    )
    refine_review: _JobTask = Field(
        default_factory=AITaskOverride,
        description="The task of the review of a refine proposal for an item of a bot",
    )
    alternatives: _JobTask = Field(
        default_factory=AITaskOverride, description="The task of the alternatives check"
    )
    consolidate: _JobTask = Field(
        default_factory=AITaskOverride,
        description="The task of the judge of `devops roadmap consolidate`",
    )
    stage: _JobTask = Field(
        default_factory=AITaskOverride,
        description="The task of the stage job: the planner of a change",
    )
    task: Annotated[
        AITaskJobOverride, Variable(fields=(*_TASK_VARIABLES, *_TASK_WINDOW_VARIABLES))
    ] = Field(
        default_factory=AITaskJobOverride,
        description="The task of the task job: the agent that works one `type/task` item",
    )
    fix_checks: Annotated[
        AIFixChecksTaskOverride, Variable(fields=(*_TASK_VARIABLES, *_TASK_WINDOW_VARIABLES))
    ] = Field(
        default_factory=AIFixChecksTaskOverride,
        description="The task of the model fix of `devops roadmap step fix-checks`",
    )
    review: Annotated[
        AIReviewTaskOverride, Variable(fields=(*_TASK_VARIABLES, *_TASK_WINDOW_VARIABLES))
    ] = Field(
        default_factory=AIReviewTaskOverride,
        description="The task of the first reviewer of `devops roadmap step review`: does the diff of a bot pull request do what its plan and its issue ask",
    )
    review_defects: Annotated[
        AIReviewDefectsTaskOverride, Variable(fields=(*_TASK_VARIABLES, *_TASK_WINDOW_VARIABLES))
    ] = Field(
        default_factory=AIReviewDefectsTaskOverride,
        description="The task of the second reviewer of `devops roadmap step review`: does the diff of a bot pull request add a defect",
    )
    brain_review: Annotated[
        AIBrainReviewTaskOverride, Variable(fields=(*_TASK_VARIABLES, *_TASK_WINDOW_VARIABLES))
    ] = Field(
        default_factory=AIBrainReviewTaskOverride,
        description="The task of the review of `devops roadmap brain daily`: the approval of a brain entry, and the relation of two entries",
    )
    project_review: _JobTask = Field(
        default_factory=AITaskOverride,
        description="The task of the model narrative of `devops roadmap review` (#4726)",
    )


class AIPriceOverride(BaseModel):
    """The price of one model in USD per million tokens, for `ai.price_overrides` (#4242)."""

    model_config = ConfigDict(
        extra="forbid", frozen=False, validate_assignment=True, hide_input_in_errors=True
    )
    prompt_usd_per_million: float = Field(
        default=0.0, ge=0.0, allow_inf_nan=False, description="Price of 1,000,000 prompt tokens"
    )
    completion_usd_per_million: float = Field(
        default=0.0,
        ge=0.0,
        allow_inf_nan=False,
        description="Price of 1,000,000 completion tokens",
    )
    cache_read_usd_per_million: float | None = Field(
        default=None,
        ge=0.0,
        allow_inf_nan=False,
        description="Price of 1,000,000 prompt tokens that the provider reads from its cache. Unset, they cost the prompt price",
    )


def is_jev_model_target(name: str) -> bool:
    """Whether `name` names a versioned TypeSafe Jev model target such as `typesafe/jev-1.14`."""
    return bool(CONST_AI_JEV_MODEL_TARGET_RE.match(name))


def is_decision_model_name(name: str) -> bool:
    """Whether `name` names a System One decision model, such as TypeSafe Jev: `typesafe/jev-1.14`,
    `jev-1.13`, a name with the prefix `typesafe:` or `system-one:`, or a gateway route of a Jev
    model, such as `litellm:typesafe/jev-1.14`. `resolve_pydantic_ai_model` builds a
    `SystemOneModel` for such a name."""
    prefix, sep, target = name.partition(":")
    if sep:
        return prefix in CONST_AI_JEV_SYSTEM_ONE_PREFIXES or is_jev_model_target(target)
    return is_jev_model_target(name)


class AIConfig(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=False, validate_assignment=True, hide_input_in_errors=True
    )
    provider: Annotated[str, Variable()] = Field(
        default=DEFAULT_AI_PROVIDER, description="AI provider (ollama | claude | copilot | openai)"
    )
    model: Annotated[str, Variable()] = Field(
        default=DEFAULT_AI_MODEL, description="Default AI model name"
    )
    decision_model: Annotated[str, Variable()] = Field(
        default="",
        description="The decision model of the registered decision points of the roadmap jobs (ADR 0044), such as `typesafe/jev-1.14`: a System One model that answers closed questions with a calibrated probability and writes no text. The gateway serves it by name. Empty means no decision model: no point sends a request, and a point with no rule does what the job did before the point. A model that writes text is refused",
    )
    api_key: str | None = Field(default=None, repr=False)
    reference_model: Annotated[str, Variable()] = Field(
        default=DEFAULT_AI_REFERENCE_MODEL,
        description="Hosted chat model whose genai-prices price values the local chat tokens in the AI spend reports",
    )
    reference_embedding_model: Annotated[str, Variable()] = Field(
        default=DEFAULT_AI_REFERENCE_EMBEDDING_MODEL,
        description="Hosted embedding model whose genai-prices price values the local embedding tokens in the AI spend reports",
    )
    reference_provider: Annotated[str, Variable()] = Field(
        default=DEFAULT_AI_REFERENCE_PROVIDER,
        description="Provider in genai-prices of the two reference models",
    )
    price_overrides: dict[str, AIPriceOverride] = Field(
        default_factory=dict,
        description="Price of a model that genai-prices does not know, by model name. A price in the file `pricing_overrides.json` of the data directory wins over the price here for the same model",
    )
    hardware_cost_usd: Annotated[float, Variable()] = Field(
        description="Cost in USD of the local AI hardware, which `devops ai cost` compares with the savings",
        default=DEFAULT_AI_HARDWARE_COST_USD,
        ge=0.0,
        allow_inf_nan=False,
    )
    reasoning_effort: Annotated[AIReasoningEffort | None, Variable()] = Field(
        default=None,
        description="AI reasoning effort level (none, minimal, low, medium, high, xhigh or max)",
    )
    supports_reasoning: bool = DEFAULT_AI_SUPPORTS_REASONING
    use_model_sampling: bool = Field(
        default=False,
        description="Leave sampling parameters to the model. When true, requests carry neither temperature, top_p nor seed.",
    )
    temperature: float = Field(default=DEFAULT_AI_TEMPERATURE, ge=0.0, allow_inf_nan=False)
    top_p: float = Field(default=DEFAULT_AI_TOP_P, ge=0.0, le=1.0, allow_inf_nan=False)
    context_window: int = Field(default=DEFAULT_AI_CONTEXT_WINDOW, gt=0)
    num_ctx: int | None = Field(default=None, gt=0)
    max_tokens: int | None = Field(default=None, gt=0)
    ollama_urls: Annotated[list[HttpUrlStr], Variable()] = Field(
        description="Ollama service URLs (comma-separated)", default_factory=list
    )
    embedding_ollama_urls: Annotated[list[HttpUrlStr], Variable()] = Field(
        default_factory=lambda: [DEFAULT_OLLAMA_EMBEDDING_CLUSTER_URL],
        description="Ollama service URLs for direct embeddings (comma-separated)",
    )
    ollama_max_parallel: Annotated[int, Variable()] = Field(
        description="Maximum parallel requests per Ollama host",
        default=DEFAULT_OLLAMA_MAX_PARALLEL,
        gt=0,
    )
    gateway_provider: str = DEFAULT_AI_GATEWAY_PROVIDER
    gateway_url: Annotated[HttpUrlStr | None, Variable()] = Field(
        default=None, description="AI gateway URL"
    )
    gateway_enabled: bool = DEFAULT_AI_GATEWAY_ENABLED
    gateway_concurrency: Annotated[dict[str, int], Variable()] = Field(
        default_factory=dict,
        description='The requests that one call sends to the AI gateway at once, by the kind of the request, as a JSON object such as `{"embedding": 1}`. `embedding` is the only kind that is read: 1 to 16, and 4 when the mapping does not hold it',
    )
    api_base_url: Annotated[HttpUrlStr | None, Variable()] = Field(
        default=None, description="AI API base URL"
    )
    allow_private_network: Annotated[bool, Variable()] = Field(
        default=False, description="Permit private-IP network targets"
    )
    max_retries: Annotated[int, Variable()] = Field(
        description="Maximum retry count for AI requests upon response validation failure. A call to the LLM gateway is also sent at most this many times again, and only when it did not reach the gateway, or when its stream failed before its first event: the gateway retries every other failure. This count does not apply to HTTP 429: the call waits for `retry-after` and goes again, with a limit of its own",
        default=DEFAULT_AI_MAX_RETRIES,
        ge=0,
    )
    request_timeout_seconds: Annotated[int, Variable()] = Field(
        description="The seconds that one pydantic-ai call to a chat group of the LLM gateway may take: every send of the call and the read of its stream. A call past it raises ModelRequestTimeout and is not sent again. Keep it above the router timeout of the gateway, so the gateway can retry a stuck attempt or fall back first. The implement step uses `roadmap.implement.request_timeout_seconds`. A structured call with a time limit of its own, such as `roadmap.intake.call_timeout_s`, uses that limit",
        default=DEFAULT_AI_REQUEST_TIMEOUT_SECONDS,
        ge=1,
    )
    timeout: float | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
        description=(
            "Seconds each LLM request waits for the next data of its reply: a streamed reply, "
            "such as every OpenAI-compatible chat reply, can take longer in total. "
            "`ai.tasks.<task>.timeout` sets one task's. Unset, a request waits "
            f"{DEFAULT_HTTP_TIMEOUT_SECONDS:g} s, and a review's analysis requests "
            f"{DEFAULT_REVIEW_TIMEOUT_SECONDS:g} s"
        ),
    )
    tasks: Annotated[AITasksConfig, Variable(segment="TASK")] = AITasksConfig()
    rag: AIRAGConfig = AIRAGConfig()
    cache: AICacheConfig = AICacheConfig()
    task_name: str | None = None

    @field_validator("gateway_concurrency", mode="before")
    @classmethod
    def _parse_gateway_concurrency(cls, value: Any) -> Any:
        """Read the limits from a JSON object, as a variable and `devops config set` give them."""
        return _json_mapping(value, "ai.gateway_concurrency", "request kind to number of requests")

    @field_validator("decision_model")
    @classmethod
    def _check_decision_model(cls, value: str) -> str:
        """Refuse a name that is not a System One decision model."""
        name = value.strip()
        if name and not is_decision_model_name(name):
            raise ValueError(
                f"ai.decision_model {name!r} names no System One decision model: name one such as "
                f"{CONST_AI_JEV_MODEL!r}, or leave it empty for no decision model"
            )
        return name

    @model_validator(mode="before")
    @classmethod
    def _migrate_legacy_fields(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data.pop("durable", None)
            if "ollama_base_url" in data:
                val = data.pop("ollama_base_url")
                if "ollama_urls" not in data and val:
                    data["ollama_urls"] = [val] if isinstance(val, str) else val
        return data

    @property
    def get_ollama_urls(self) -> list[str]:
        """Return non-empty list of Ollama base URLs."""
        if not self.ollama_urls:
            return []

        from urllib.parse import urlsplit, urlunsplit

        from devops_cli.exceptions.config import ConfigurationError

        cleaned: list[str] = []
        for u in self.ollama_urls:
            raw = (u or "").strip().rstrip("/")
            if not raw:
                continue
            parts = urlsplit(raw)
            scheme = parts.scheme.lower()
            if scheme not in ("http", "https") or not parts.netloc or not parts.hostname:
                raise ConfigurationError(
                    f"Invalid ai.ollama_urls entry '{u}': must have http or https scheme and host",
                    key="ai.ollama_urls",
                )
            cleaned.append(
                urlunsplit((scheme, parts.netloc, parts.path, parts.query, parts.fragment)).rstrip(
                    "/"
                )
            )
        return cleaned

    @property
    def get_embedding_ollama_urls(self) -> list[str]:
        """Return non-empty list of Ollama base URLs for embedding."""
        if not self.embedding_ollama_urls:
            return []

        from urllib.parse import urlsplit, urlunsplit

        from devops_cli.exceptions.config import ConfigurationError

        cleaned: list[str] = []
        for u in self.embedding_ollama_urls:
            raw = (u or "").strip().rstrip("/")
            if not raw:
                continue
            parts = urlsplit(raw)
            scheme = parts.scheme.lower()
            if scheme not in ("http", "https") or not parts.netloc or not parts.hostname:
                raise ConfigurationError(
                    f"Invalid ai.embedding_ollama_urls entry '{u}': must have http or https scheme and host",
                    key="ai.embedding_ollama_urls",
                )
            cleaned.append(
                urlunsplit((scheme, parts.netloc, parts.path, parts.query, parts.fragment)).rstrip(
                    "/"
                )
            )
        return cleaned

    def for_task(self, task: str) -> AIConfig:
        """Return a copy with task-specific overrides from ai.tasks.<task> applied. A field that
        the task leaves unset keeps the value of `ai`: no task takes a field of another task
        (#5903)."""
        override: AITaskOverride = getattr(self.tasks, task, AITaskOverride())
        updates = {
            k: v
            for k, v in {
                "provider": override.provider,
                "model": override.model,
                "reasoning_effort": override.reasoning_effort,
                "supports_reasoning": override.supports_reasoning,
                "use_model_sampling": override.use_model_sampling,
                "temperature": override.temperature,
                "top_p": override.top_p,
                "context_window": override.context_window,
                "num_ctx": override.num_ctx,
                "max_tokens": override.max_tokens,
                "ollama_urls": override.ollama_urls,
                "ollama_max_parallel": override.ollama_max_parallel,
                "max_retries": override.max_retries,
                "timeout": override.timeout,
            }.items()
            if v is not None
        } | self._task_endpoint_updates(override)
        if task in AITasksConfig.model_fields:
            updates["task_name"] = task
        else:
            updates["task_name"] = None
        return self.model_copy(update=updates) if updates else self

    def _task_endpoint_updates(self, override: AITaskOverride) -> dict[str, str | None]:
        """Resolve a task's endpoints so no request reaches a base URL set for another provider.

        A task's own api_base_url applies to its provider; on a gateway task it is that task's
        gateway address. The global api_base_url carries over only to tasks that keep the global
        provider.
        """
        provider = override.provider or self.provider
        updates: dict[str, str | None] = {}
        if override.api_base_url:
            key = "gateway_url" if provider == CONST_AI_GATEWAY_PROVIDER else "api_base_url"
            updates[key] = override.api_base_url
        if provider != self.provider and "api_base_url" not in updates:
            updates["api_base_url"] = None
        return updates


_DEFAULT_CHILD_DATA_PATHS: tuple[tuple[str, Path, Path], ...] = (
    ("analysis_dir", DEFAULT_ANALYSIS_DATA_DIR, Path("analysis")),
    ("reviews_dir", DEFAULT_REVIEWS_DATA_DIR, Path("reviews")),
    ("models_dir", DEFAULT_MODELS_DATA_DIR, Path("models")),
    ("cache_dir", DEFAULT_CACHE_DATA_DIR, Path("cache")),
    ("benchmarks_dir", DEFAULT_BENCHMARKS_DATA_DIR, Path("benchmarks")),
    ("rag_dir", DEFAULT_RAG_DATA_DIR, Path("rag")),
    ("samples_dir", DEFAULT_SAMPLES_DATA_DIR, Path("samples")),
    ("runs_dir", DEFAULT_RUNS_DATA_DIR, Path("runs")),
    ("tls_dir", DEFAULT_TLS_DATA_DIR, Path("tls")),
    ("audit_log_path", DEFAULT_AUDIT_LOG_PATH, Path("logs/audit.jsonl")),
    ("feedback_dataset_path", DEFAULT_FEEDBACK_DATASET_PATH, Path("feedback_dataset.jsonl")),
)


class GitHubAppConfig(BaseModel):
    """The GitHub App that the roadmap Service and the cluster jobs act as (ADR 0059).

    Its private key is the managed credential `service.github_app.private_key`. A process acts as
    the App only when its environment holds that key, as Secret `devops/devops-cli` gives it to
    the cluster's pods; a workstation keeps the gh login of its person.
    """

    model_config = ConfigDict(extra="forbid", validate_assignment=True, hide_input_in_errors=True)

    app_id: Annotated[int | None, Variable()] = Field(
        default=None,
        gt=0,
        description="ID of the GitHub App that the roadmap Service and the cluster jobs act as",
    )
    installation_ids: Annotated[dict[str, int], Variable()] = Field(
        default_factory=dict,
        description=(
            "Map from GitHub owner login (case-insensitive) to the App's installation ID on that "
            "account"
        ),
    )
    slug: Annotated[str | None, Variable()] = Field(
        default=None,
        min_length=1,
        description="Slug of the GitHub App; its bot's login is `<slug>[bot]`",
    )
    token_repository: Annotated[str | None, Variable()] = Field(
        default=None,
        pattern=r"^[\w.-]+/[\w.-]+$",
        description=(
            "owner/name of the one repository that an installation token may name. Set on a "
            "runner Job by the Service, so a step cannot push to another repository. Refine files "
            "a deferred part in another repository with a token that names that repository. With it "
            "unset, a token covers every repository of the installation. It also names the task "
            "repository of the RAG search of the process"
        ),
    )

    drift_check: Annotated[bool, Variable()] = Field(
        default=False,
        description=(
            "Ask for an installation token with the permissions of the drift check only "
            "(CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS): read, and Contents write and "
            "Administration write, which GitHub needs to give the merge settings, the bypass "
            "actors of a ruleset and the Code Quality setup. Set on the nightly drift Job. The "
            "ConfigMap does not carry it"
        ),
    )

    @field_validator("installation_ids", mode="before")
    @classmethod
    def _parse_installation_ids(cls, value: Any) -> Any:
        """Read the owner-to-installation map from a JSON object when set through an env variable."""
        value = _json_mapping(
            value, "service.github_app.installation_ids", "owner to installation ID"
        )
        if isinstance(value, dict):
            for owner, inst_id in value.items():
                if isinstance(inst_id, bool):
                    raise ValueError(
                        f"Installation ID for owner {owner!r} must be a positive integer"
                    )
        return value

    @field_validator("installation_ids")
    @classmethod
    def _validate_installation_ids(cls, value: dict[str, int]) -> dict[str, int]:
        """Validate owner logins and positive integer installation IDs, keyed casefolded."""
        from devops_cli.github.repo_ref import is_name_segment

        normalized: dict[str, int] = {}
        for raw_owner, inst_id in value.items():
            owner = str(raw_owner).strip()
            if not is_name_segment(owner) or "." in owner:
                raise ValueError(
                    f"Invalid GitHub owner {raw_owner!r} in service.github_app.installation_ids"
                )
            if isinstance(inst_id, bool) or inst_id <= 0:
                raise ValueError(f"Installation ID for owner {owner!r} must be a positive integer")
            key = owner.casefold()
            if key in normalized:
                raise ValueError(
                    f"Duplicate GitHub owner {owner!r} in service.github_app.installation_ids"
                )
            normalized[key] = inst_id
        return normalized

    def installation_id_for(self, owner: str) -> int | None:
        """Return the installation ID configured for `owner` (case-insensitive), or None."""
        key = owner.strip().casefold()
        return self.installation_ids.get(key) if key else None

    @field_validator("token_repository")
    @classmethod
    def _segments_are_names(cls, value: str | None) -> str | None:
        """No segment of `owner/name` is `.` or `..`: the pattern lets them through, and they
        are no repository."""
        if value is not None and {".", ".."} & set(value.split("/")):
            raise ValueError(f"{value!r} has a dot segment; use owner/name")
        return value

    @property
    def bot_login(self) -> str | None:
        """The login GitHub gives the App's bot, `<slug>[bot]`, or None without a slug."""
        return f"{self.slug}[bot]" if self.slug else None


def _check_nested(inner: tuple[int, str], outer: tuple[int, str]) -> None:
    """Refuse an inner limit above its outer limit, with the names of both settings (#5440)."""
    if inner[0] > outer[0]:
        raise ConfigurationError(f"{inner[1]} must not be above {outer[1]}")


_INTERVAL_MINUTES_TEXT = "The minutes from the start of a round of this row of the Service to the start of its next round, while its queue holds fewer items than `backlog_threshold`. Each round reads it again, so a change needs no restart"


def _interval_minutes(default: int) -> Any:
    """The field `interval_minutes` of a row whose old fixed interval is `default` (#5470)."""
    return Field(description=_INTERVAL_MINUTES_TEXT, default=default, ge=1)


class RowCadenceConfig(BaseModel):
    """How often the Service runs one row (#5470): its interval, and the shorter interval while the
    queue of the row holds `backlog_threshold` or more items. The rule applies
    only when both backlog settings have a value. Each section that holds the cadence of a row
    sets the default of `interval_minutes` to the old fixed interval of the row."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    interval_minutes: Annotated[int, Variable()] = Field(description=_INTERVAL_MINUTES_TEXT, ge=1)
    backlog_interval_minutes: Annotated[int | None, Variable()] = Field(
        description="The minutes from the start of a round of this row to the start of its next round, while its queue holds `backlog_threshold` or more items. Empty by default, which turns the backlog rule off. It must not be above `interval_minutes`",
        default=None,
        ge=1,
    )
    backlog_threshold: Annotated[int | None, Variable()] = Field(
        description="The count of items in the queue of this row from which the row runs at `backlog_interval_minutes`. The row counts its queue from the listing that its round reads, and the row `alternatives` also counts it before the Service judges whether the row is due. Empty by default, which turns the backlog rule off",
        default=None,
        ge=1,
    )

    @model_validator(mode="after")
    def _backlog_not_slower(self) -> Self:
        """A backlog interval is not above the interval: a larger queue never makes a longer
        loop."""
        if (
            self.backlog_interval_minutes is not None
            and self.backlog_interval_minutes > self.interval_minutes
        ):
            raise ValueError("backlog_interval_minutes must not be above interval_minutes")
        return self

    def minutes_for(self, queue: int | None) -> int:
        """The minutes between two rounds of the row while its queue holds `queue` items: the
        backlog interval when the rule has both settings and the queue is at the threshold or
        above, else the interval. An unknown queue (None) keeps the interval."""
        if (
            queue is not None
            and self.backlog_threshold is not None
            and self.backlog_interval_minutes is not None
            and queue >= self.backlog_threshold
        ):
            return self.backlog_interval_minutes
        return self.interval_minutes


def _check_filter_entries(entries: list[str]) -> list[str]:
    """Each entry of a job filter is `family=value` over the label families of the filter."""
    for entry in entries:
        split_filter_entry(entry)
    return entries


class _EvaluateSettingsMixin(BaseModel):
    """Per-job opt-in controls for the post-attempt evaluation step (#5525)."""

    _EVALUATE_SETTING: ClassVar[str] = "roadmap.evaluate"

    evaluate: Annotated[EvaluateMode, Variable()] = Field(
        description=(
            "Whether this job runs the optional post-attempt evaluation step after each attempt: "
            "`off` runs nothing, `failures` runs on failed attempts, `sample` runs on a "
            "deterministic share set by `evaluate_sample`, and `all` runs on every attempt"
        ),
        default=DEFAULT_ROADMAP_EVALUATE,
    )
    evaluate_sample: Annotated[float, Variable()] = Field(
        description=(
            "Target fraction of attempts evaluated when `evaluate` is `sample`, between 0 and 1"
        ),
        default=DEFAULT_ROADMAP_EVALUATE_SAMPLE,
        gt=0.0,
        le=1.0,
    )

    @field_validator("evaluate", mode="before")
    @classmethod
    def _check_evaluate(cls, value: Any) -> EvaluateMode:
        if isinstance(value, EvaluateMode):
            return value
        if isinstance(value, str):
            try:
                return EvaluateMode(value)
            except ValueError:
                pass
        accepted = ", ".join(VALID_EVALUATE_MODES)
        raise ValueError(f"{cls._EVALUATE_SETTING} must be one of {accepted}; got {value!r}")


def _one_branch_run(value: int) -> int:
    """Refuse more than one run for a job whose row reads no `branch_runs` (#11390)."""
    if value > 1:
        raise ConfigurationError(
            "branch_runs above 1 has no effect here, for no row of this job reads it: only "
            "roadmap.refine.branch_runs takes a value above 1"
        )
    return value


class RoadmapStageConfig(RowCadenceConfig, _EvaluateSettingsMixin):
    _EVALUATE_SETTING: ClassVar[str] = "roadmap.stage.evaluate"
    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    interval_minutes: Annotated[int, Variable()] = _interval_minutes(
        DEFAULT_ROADMAP_STAGE_INTERVAL_MINUTES
    )

    filter: Annotated[list[str], Variable()] = Field(
        description="The labels of the items that the stage job takes, as entries `family=value` over the families status, priority, type, value and effort: the values of one family are alternatives, and the families all apply; the job also takes Ready items only",
        default_factory=lambda: list(DEFAULT_ROADMAP_STAGE_FILTER),
        min_length=1,
    )
    limit: Annotated[int, Variable()] = Field(
        description="The most items that one run of `devops roadmap stage` by a person takes. The stage row of the Service takes the free slots of `roadmap.stage.jobs` and plans each item in a stage Job of its own",
        default=DEFAULT_ROADMAP_STAGE_LIMIT,
        ge=1,
    )
    branch_runs: Annotated[int, Variable(), AfterValidator(_one_branch_run)] = Field(
        description="How many runs of the job work on one item at the same time (#5533, AW-J5). The only value is 1: no row of this job reads the setting, so the settings load refuses a value above 1 (#11390)",
        default=DEFAULT_ROADMAP_BRANCH_RUNS,
        ge=1,
    )
    planned_limit: Annotated[int, Variable()] = Field(
        description="The count of open Planned items at which the stage job plans only items with the priority P0-Critical or P1-High. The item that `--item` names also passes the limit. `devops roadmap explain` names the limit for an item that it holds, and `devops roadmap inbox` states when it holds",
        default=DEFAULT_ROADMAP_STAGE_PLANNED_LIMIT,
        ge=1,
    )
    plan_defect_limit: Annotated[int, Variable()] = Field(
        description="How many failures of one item on the same body the stage job counts before it asks for a split: the `plan_defect` failures of a plan, and the ends of a stage Job with the class `timeout` or `plan_defect`, and a `ci_infra` end of the agent phase that `publish` of a stage Job on its phases reads. An outage of the provider, of GitHub or of the cluster does not count. The failure that reaches this count returns the item to New with one comment that lists the problems of the last plan, or that asks refine to split the item after the last Job. The settings load refuses a value above 4 times the default",
        default=DEFAULT_ROADMAP_STAGE_PLAN_DEFECT_LIMIT,
        ge=1,
        le=CONST_ROADMAP_LIMIT_CEILING_FACTOR * DEFAULT_ROADMAP_STAGE_PLAN_DEFECT_LIMIT,
    )
    jobs: Annotated[int, Variable()] = Field(
        description="The most stage Jobs that run at once in the cluster, for every repository together: each stage Job reports the shared GitHub request budget of `service.github_requests_per_hour` and its own telemetry `service.instance.id` equal to its Job name. The stage row of the Service lists the stage Jobs by their component label, and creates a Job for each Ready item that the selection takes, up to this count less the Jobs that run (#6364, #9798)",
        default=DEFAULT_ROADMAP_STAGE_JOBS,
        ge=1,
    )
    time_budget_seconds: Annotated[int, Variable()] = Field(
        description="The most seconds that a stage Job (`devops roadmap stage --job-item`) may plan its item, counted from its start. The stage agent passes the seconds left to `Agent.run_sync(timeout=...)`, so a running model call stops when the budget ends. The Job cuts the budget to the deadline of the Job less 1800 seconds, for the publish. SIGTERM after the end of the budget is the deadline of the Job: the Job records the class and checks in. The value must be above `roadmap.mcp.timeout_seconds` and at most 9000, the deadline of CronJob roadmap-stage less the margin",
        default=DEFAULT_ROADMAP_STAGE_TIME_BUDGET_SECONDS,
        ge=1,
        le=CONST_ROADMAP_STAGE_JOB_DEADLINE_SECONDS - CONST_ROADMAP_STAGE_JOB_MARGIN_SECONDS,
    )
    job: Annotated[str | None, Variable()] = Field(
        description="The name of the stage Job that this process is the pod of. The Service sets it on each stage Job, and no other process sets it. At its end the Job writes its result to the job record of its item, and clears the check-out of the Service, only when the check-out names this Job. A pod that runs again in the same Job removes the branch that its own intent mark names at once",
        default=None,
    )
    job_deadline: Annotated[AwareDatetime | None, Variable()] = Field(
        description="The time at which the deadline of the stage Job of this pod ends, as an ISO 8601 time with its offset. The Service sets it on each stage Job. The Job cuts `time_budget_seconds` to this time less 1800 seconds",
        default=None,
    )
    engine: Annotated[StageEngineMode, Variable()] = Field(
        description="The harness engine of the stage agent phase: `coder` (default stock Coder) or `kilo` (headless Kilo CLI trial) (#7269)",
        default=DEFAULT_ROADMAP_STAGE_ENGINE,
    )
    engine_share: Annotated[int, Variable()] = Field(
        description="Percentage (0 to 100) of stage attempts routed deterministically to Kilo by `(item, job)` when `roadmap.stage.engine` is `coder` (#7269)",
        default=DEFAULT_ROADMAP_STAGE_ENGINE_SHARE,
        ge=0,
        le=100,
    )

    _check_filter = field_validator("filter")(_check_filter_entries)


class RoadmapImplementConfig(RowCadenceConfig, _EvaluateSettingsMixin):
    _EVALUATE_SETTING: ClassVar[str] = "roadmap.implement.evaluate"
    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    interval_minutes: Annotated[int, Variable()] = _interval_minutes(
        DEFAULT_ROADMAP_IMPLEMENT_INTERVAL_MINUTES
    )

    filter: Annotated[list[str], Variable()] = Field(
        description="The labels of the items that the implement job takes, as entries `family=value` over the families status, priority, type, value and effort: the values of one family are alternatives, and the families all apply; the job also takes only Ready and Planned items, and the item in progress of a Job that no round reported. `--filter` replaces the setting for one run",
        default_factory=lambda: list(DEFAULT_ROADMAP_IMPLEMENT_FILTER),
        min_length=1,
    )
    effort: Annotated[list[str], Variable()] = Field(
        description="The effort values of the implement job's passes, in order. The job takes an item of the first effort. It takes an item of the next effort only when no item of the first effort is selectable. Each value is `low`, `medium` or `high`, given once. A high-effort item stays out of the default set",
        default_factory=lambda: list(DEFAULT_ROADMAP_IMPLEMENT_EFFORT),
        min_length=1,
    )
    in_runner: Annotated[bool, Variable()] = Field(
        description="Whether this process is the pod of a runner Job. Only then does `devops roadmap implement --confirm` run the agent. The shell of the agent is no security boundary: the runner is the sandbox, with a narrow token and no other credential. The Service pod and a workstation keep this false",
        default=False,
    )
    branch_runs: Annotated[int, Variable(), AfterValidator(_one_branch_run)] = Field(
        description="How many runs of the job work on one item at the same time (#5533, AW-J5). The only value is 1: no row of this job reads the setting, so the settings load refuses a value above 1 (#11390)",
        default=DEFAULT_ROADMAP_BRANCH_RUNS,
        ge=1,
    )
    repair_rounds: Annotated[int, Variable()] = Field(
        description="The most times that the agent of an implement or fix-checks Job gets the output of a failed hook of the repository back, to fix the cause in the same conversation. When no round is left, the run stops. 0 gives the agent no repair round",
        default=DEFAULT_ROADMAP_IMPLEMENT_REPAIR_ROUNDS,
        ge=0,
    )
    max_requests: Annotated[int, Variable()] = Field(
        description="The most model requests of one run of the agent of a Job, its repair rounds included: the loop guard of the run. A run that reaches it stops with the class `limit_reached`. The settings load refuses a value above 4 times the default",
        default=DEFAULT_ROADMAP_IMPLEMENT_MAX_REQUESTS,
        ge=1,
        le=CONST_ROADMAP_LIMIT_CEILING_FACTOR * DEFAULT_ROADMAP_IMPLEMENT_MAX_REQUESTS,
    )
    max_tool_calls: Annotated[int, Variable()] = Field(
        description="The most tool calls of one run of the agent of a Job, its repair rounds included: the loop guard of the run. A run that passes it stops. The settings load refuses a value above 4 times the default",
        default=DEFAULT_ROADMAP_IMPLEMENT_MAX_TOOL_CALLS,
        ge=1,
        le=CONST_ROADMAP_LIMIT_CEILING_FACTOR * DEFAULT_ROADMAP_IMPLEMENT_MAX_TOOL_CALLS,
    )
    step_time_limit_seconds: Annotated[int, Variable()] = Field(
        description="The seconds that the agent of a fix-checks Job gets from the start of `prepare_round`: `Agent.run_sync(timeout=...)`, the hook install and the hook runs stop at this end time with class `timeout`, and the deadline of the Job is this limit plus a margin. It must be above `command_timeout_seconds` and `request_timeout_seconds`",
        default=DEFAULT_ROADMAP_IMPLEMENT_STEP_TIME_LIMIT_SECONDS,
        ge=1,
    )
    continuations_per_item: Annotated[int, Variable()] = Field(
        description="The most Jobs that the Service starts to continue the run of one item whose runner Job ended with no result. These are a pod that the kernel killed or evicted, a stalled Job that the Service ended, and a Job that no longer exists. Only a stop whose failure class has the default action `retry` is continued. A Job that failed at its start (class `job_start_failed`) uses one continuation too. An out-of-memory kill stops the continuation only when the log of the Job shows it. The new Job takes the branch from `origin`. Only `publish` pushes, at the end of a run, so a continuation runs every group of the Job that ended again. At the limit, the item stays Blocked until a trusted `implement: retry` comment. 0 turns the continuation off",
        default=DEFAULT_ROADMAP_IMPLEMENT_CONTINUATIONS_PER_ITEM,
        ge=0,
    )
    request_timeout_seconds: Annotated[int, Variable()] = Field(
        description="The seconds that one model call of the agent of a Job may take: every send of the call and the read of its stream. A call that runs past it ends the run as stopped. Keep it above the router timeout of the LLM gateway (900 s in the stack), so the gateway can retry a stuck attempt or fall back first. It must not be above `step_time_limit_seconds`",
        default=DEFAULT_ROADMAP_IMPLEMENT_REQUEST_TIMEOUT_SECONDS,
        ge=1,
    )
    command_timeout_seconds: Annotated[int, Variable()] = Field(
        description="The seconds that one command of a Job may run: the install and each run of the hooks of the repository, and `uv lock` in a rebase. A command that runs past it stops the run or fails the check",
        default=DEFAULT_ROADMAP_IMPLEMENT_COMMAND_TIMEOUT_SECONDS,
        ge=1,
    )
    deadline_stall_seconds: Annotated[int, Variable()] = Field(
        description="How long the log of a runner Job may stay unchanged before the Service ends the Job by its deadline. It must be above the longest wait in which the runner writes no line, such as a command (`command_timeout_seconds`) or a model call (`request_timeout_seconds`), and not above the extension",
        default=DEFAULT_ROADMAP_IMPLEMENT_DEADLINE_STALL_SECONDS,
        ge=1,
    )
    deadline_extension_seconds: Annotated[int, Variable()] = Field(
        description="How far ahead of the last progress the Service keeps the deadline of a runner Job. A Job starts with this deadline, and each change of its log sets the deadline to the seconds since the start plus this step, up to the ceiling. It must not be below the stall, or the deadline would pass before the Service sees the stall",
        default=DEFAULT_ROADMAP_IMPLEMENT_DEADLINE_EXTENSION_SECONDS,
        ge=1,
    )
    deadline_ceiling_seconds: Annotated[int, Variable()] = Field(
        description="The longest deadline of a runner Job, in seconds, however much progress it makes. The admission policy `roadmap-service-jobs` refuses a deadline above 14400, so a value above that is refused here",
        default=DEFAULT_ROADMAP_IMPLEMENT_DEADLINE_CEILING_SECONDS,
        ge=1,
        le=CONST_ROADMAP_IMPLEMENT_DEADLINE_CAP_SECONDS,
    )
    max_parallel_jobs: Annotated[int, Variable()] = Field(
        description="The most implement Jobs that the Service creates for one repository at a time, each on a disjoint file set. 1 creates one Job at a time",
        default=DEFAULT_ROADMAP_IMPLEMENT_MAX_PARALLEL_JOBS,
        ge=1,
    )

    @model_validator(mode="after")
    def _deadline_settings_agree(self) -> RoadmapImplementConfig:
        """The stall is not above the extension, and the extension is not above the ceiling."""
        if self.deadline_stall_seconds > self.deadline_extension_seconds:
            raise ValueError("deadline_stall_seconds must not be above deadline_extension_seconds")
        if self.deadline_extension_seconds > self.deadline_ceiling_seconds:
            raise ValueError(
                "deadline_extension_seconds must not be above deadline_ceiling_seconds"
            )
        return self

    @model_validator(mode="after")
    def _limits_nest(self) -> RoadmapImplementConfig:
        """The deadline of a model call is not above the time limit of its step (#5965). The error
        names both settings."""
        _check_nested(
            (self.request_timeout_seconds, "request_timeout_seconds"),
            (self.step_time_limit_seconds, "step_time_limit_seconds"),
        )
        return self

    _check_filter = field_validator("filter")(_check_filter_entries)

    @field_validator("effort")
    @classmethod
    def _check_effort(cls, values: list[str]) -> list[str]:
        """Each value is an effort value of the size options, lower case, and no value is given
        twice, so each pass of the implement job runs once (#3385)."""
        efforts = {option.lower() for option in CONST_ROADMAP_SIZE_OPTIONS}
        seen: set[str] = set()
        for value in values:
            if value not in efforts:
                raise ValueError(ERRORS.config.implement_effort_unknown.format(value=value))
            if value in seen:
                raise ValueError(ERRORS.config.implement_effort_repeated.format(value=value))
            seen.add(value)
        return values


class ServiceApiConfig(BaseModel):
    """Settings of the cluster-private roadmap Service read-only API (#4586, ADR 0029)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    url: Annotated[str, Variable()] = Field(
        default="",
        description=(
            "Base URL of the roadmap Service read API for `devops roadmap service`; when empty, "
            "each command forwards a local port to the Service with `kubectl port-forward`"
        ),
    )

    tokens: Annotated[dict[str, str], Variable()] = Field(
        default_factory=dict,
        description=(
            "Named read-only bearer tokens for the roadmap Service read API as a JSON object "
            "mapping token name to token value (read from DEVOPS_CLI_SERVICE_API_TOKENS)"
        ),
    )

    @field_validator("tokens", mode="before")
    @classmethod
    def _parse_tokens(cls, value: Any) -> Any:
        """Read the token map from a JSON object when set through an environment variable."""
        value = _json_mapping(value, "service.api.tokens", "token name to token")
        if isinstance(value, dict):
            for name, token in value.items():
                if (
                    not isinstance(name, str)
                    or not name.strip()
                    or not isinstance(token, str)
                    or not token
                ):
                    raise ValueError(
                        "service.api.tokens entries must map non-empty string names to non-empty strings"
                    )
        return value


class ServiceConfig(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    repos: Annotated[list[str], Variable()] = Field(
        description="Target repository list for service mode", default_factory=list
    )
    preview: Annotated[bool, Variable()] = Field(
        description="Start the roadmap Service in preview mode without GitHub App credentials or webhook secret, refusing GitHub writes and webhooks",
        default=False,
    )
    api: ServiceApiConfig = Field(default_factory=ServiceApiConfig)
    github_app: GitHubAppConfig = Field(default_factory=GitHubAppConfig)
    webhook_url: Annotated[str, Variable()] = Field(
        description="Public URL of the Service's GitHub App webhook route, which onboarding compares with GET /app/hook/config",
        default=DEFAULT_SERVICE_WEBHOOK_URL,
    )
    github_requests_per_hour: Annotated[int, Variable()] = Field(
        description="The most GitHub requests the Service and cluster Jobs of one GitHub App installation send together in any one hour in `valkey-roadmap`, for each rate-limit resource of GitHub (`core`, `graphql`, `search`); a 304 answer keeps its place, and a request that its window has no room for waits. The alert RoadmapServiceGitHubRequestsHigh follows this limit",
        default=DEFAULT_SERVICE_GITHUB_REQUESTS_PER_HOUR,
        gt=0,
    )
    github_content_requests_per_minute: Annotated[int, Variable()] = Field(
        description="The most content-generating GitHub requests the Service and cluster Jobs of one GitHub App installation send together in any one minute in `valkey-roadmap`, under GitHub's secondary limit of 80 a minute",
        default=DEFAULT_SERVICE_GITHUB_CONTENT_REQUESTS_PER_MINUTE,
        gt=0,
        le=80,
    )
    github_content_requests_per_hour: Annotated[int, Variable()] = Field(
        description="The most content-generating GitHub requests the Service and cluster Jobs of one GitHub App installation send together in any one hour in `valkey-roadmap`, under GitHub's secondary limit of 500 an hour",
        default=DEFAULT_SERVICE_GITHUB_CONTENT_REQUESTS_PER_HOUR,
        gt=0,
        le=500,
    )

    model_call_concurrency: Annotated[int, Variable()] = Field(
        description="The most model calls of the local tier the Service keeps in flight at once; a call that waits does so in the Service, where no stall timer runs",
        default=DEFAULT_SERVICE_MODEL_CALL_CONCURRENCY,
        ge=1,
    )
    model_call_concurrency_hosted: Annotated[int, Variable()] = Field(
        description="The most model calls of the hosted tier the Service keeps in flight at once, apart from the slots of the local tier; a call that waits does so in the Service, where no stall timer runs",
        default=DEFAULT_SERVICE_MODEL_CALL_CONCURRENCY_HOSTED,
        ge=1,
    )
    model_call_slot_timeout_seconds: Annotated[float, Variable()] = Field(
        description="The longest a model call waits in the Service for a slot of its tier; a longer wait fails the call",
        default=DEFAULT_SERVICE_MODEL_CALL_SLOT_TIMEOUT_SECONDS,
        gt=0,
    )
    max_failed_rounds: Annotated[int, Variable()] = Field(
        description="How many rounds in a row a roadmap job may fail before the Service suspends it until its input changes or its retry time comes; the retry time is the last failed round plus the wait of its failure class",
        default=DEFAULT_SERVICE_MAX_FAILED_ROUNDS,
        ge=1,
    )

    @field_validator("repos", mode="before")
    @classmethod
    def _parse_repos(cls, v: Any) -> list[str]:
        if isinstance(v, str):
            trimmed = v.strip()
            if not trimmed:
                return []
            if trimmed.startswith("[") and trimmed.endswith("]"):
                try:
                    parsed = json.loads(trimmed)
                    if isinstance(parsed, list):
                        return [str(item) for item in parsed if item]
                except json.JSONDecodeError:
                    pass
            return [part.strip() for part in trimmed.split(",") if part.strip()]
        if isinstance(v, list):
            if (
                len(v) == 1
                and isinstance(v[0], str)
                and v[0].startswith("[")
                and v[0].endswith("]")
            ):
                try:
                    parsed = json.loads(v[0])
                    if isinstance(parsed, list):
                        return [str(item) for item in parsed if item]
                except json.JSONDecodeError:
                    pass
            return [str(item) for item in v if item]
        return []

    @field_validator("repos")
    @classmethod
    def _repos_are_distinct_repositories(cls, values: list[str]) -> list[str]:
        """Each entry is `owner/name` (`RepoRef`), and no two entries name one repository, also
        in two spellings, so each repository gets one set of names and keys (#4533)."""
        seen: dict[RepoRef, str] = {}
        for value in values:
            try:
                repo = RepoRef(value)
            except DevOpsValidationError as exc:
                raise DevOpsValidationError(
                    ERRORS.config.service_repo_invalid.format(value=value[:80]),
                    field="service.repos",
                ) from exc
            if repo in seen:
                raise DevOpsValidationError(
                    ERRORS.config.service_repo_repeated.format(
                        key=repo.key, first=seen[repo], second=value
                    ),
                    field="service.repos",
                )
            seen[repo] = value
        return values


class AlternativesConfig(RowCadenceConfig, _EvaluateSettingsMixin):
    """`devops roadmap alternatives` (#2650) and the Service's row of it (#2652), with the cadence
    of that row (#5470)."""

    _EVALUATE_SETTING: ClassVar[str] = "roadmap.alternatives.evaluate"

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    interval_minutes: Annotated[int, Variable()] = _interval_minutes(
        DEFAULT_ROADMAP_ALTERNATIVES_INTERVAL_MINUTES
    )

    limit: int = Field(
        description="Most items that one run of the alternatives check, or one Service round of it, checks",
        default=DEFAULT_ROADMAP_ALTERNATIVES_LIMIT,
        ge=1,
    )

    first_pass_limit: int = Field(
        description="Most items that one run of the alternatives check, or one Service round of it, checks while an item has no check: the round takes only items with no check, the highest priority first, and no recheck",
        default=DEFAULT_ROADMAP_ALTERNATIVES_FIRST_PASS_LIMIT,
        ge=1,
    )

    recheck_days: int = Field(
        description="Days after which an item's check for an open alternative tool is old and the item is checked again",
        default=DEFAULT_ROADMAP_ALTERNATIVES_RECHECK_DAYS,
        ge=1,
    )

    retry_days: int = Field(
        description="Days after a failed check of an item before the alternatives check takes the item again. The first failures of the infrastructure in a row, such as a failed call of the model provider, wait 1 hour",
        default=DEFAULT_ROADMAP_ALTERNATIVES_RETRY_DAYS,
        ge=1,
    )

    inventory_paths: list[str] = Field(
        description="Paths of a clone, relative to its root, whose files the alternatives check reads for the tools that the repository deploys; a covers or partly tool is in use when they hold its full owner/name, a package install line that names it, or an exact entry of the tool list of the source modules",
        default_factory=lambda: list(DEFAULT_ROADMAP_ALTERNATIVES_INVENTORY_PATHS),
    )

    references: Annotated[RowMode, Variable()] = Field(
        description="What the reference step of the alternatives check does after the verdict of an item (ADR 0048). The step searches public code for reference implementations and official documentation, and verifies each link. `off` runs no step. `plan` writes the verified links to the log and counts them, and changes no issue text and no job record. `on` also writes at most 3 permalinks and at most 3 documentation links in the block and the comment, and records them in `alternatives.refs`",
        default=DEFAULT_ROADMAP_ALTERNATIVES_REFERENCES,
    )

    adr_conflicts: Annotated[RowMode, Variable()] = Field(
        description="What the alternatives check and refine do when an item asks for an option that an ADR in force rejects (`off`, `plan`, or `on`). `off` records no conflict. `plan` (default) writes `alternatives.adr_conflict` and one block line without stopping refine. `on` also makes refine set `next_step` to `edit` until the body is edited and rechecked cleanly",
        default=DEFAULT_ROADMAP_ALTERNATIVES_ADR_CONFLICTS,
    )

    references_mcp_url: Annotated[str | None, Variable()] = Field(
        description="The URL of an MCP server with a code search tool, such as the grep.app server, that the reference step of the alternatives check asks as an optional provider for a public repository. The step sends it the queries of an item and reads the GitHub file links of its answer. A server that is down at the start of a run is left out, and the run continues. With no URL the step has the two GitHub providers only",
        default=None,
    )

    github_token_file: Annotated[Path | None, Variable()] = Field(
        description=(
            "The file that holds the installation GitHub token of the `roadmap-alternatives` pod, "
            "which the init container of its WorkflowTemplate writes. The process gives that token "
            "to its `gh` and `git` children, so the main container holds no App key. Empty: the "
            "process uses the token of `gh auth token`"
        ),
        default=None,
    )


def _brain_cap(default: int, description: str) -> Any:
    """The field of one hard cap of the brain writes (#9691, ADR 0048): the default is the budget,
    and the ceiling is the default, so a setting lowers the cap and never raises it."""
    return Field(description=description, default=default, ge=1, le=default)


class BrainSignalRow(BaseModel):
    """One signal row read by `brain-weekly` through the fact catalog (#4693)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    fact_id: str = Field(
        description="Fact id in src/devops_cli/roadmap/project_review/catalog.yaml"
    )
    threshold: float | None = Field(
        description="Threshold value for flagging the signal, or null for report-only signals",
        default=None,
    )
    period: str = Field(description="Window period of the signal", default="7d")
    note: str = Field(description="Short owner note for the signal", default="")


def _default_brain_signals() -> list[BrainSignalRow]:
    return [
        BrainSignalRow(fact_id=fact_id, threshold=threshold, period=period, note=note)
        for fact_id, threshold, period, note in DEFAULT_ROADMAP_BRAIN_SIGNALS
    ]


class RoadmapBrainConfig(BaseModel):
    """What the roadmap jobs read of the project brain (ADR 0071 item 1, ADR 0072 item 6), and where
    a workstation finds its endpoint (#9694)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    url: Annotated[BrainUrlStr | None, Variable()] = Field(
        description="URL of the brain endpoint of the cluster, such as `https://brain.example.com/brain/mcp`. When it is set, the `devops brain` commands that read or write entries, and the stdio MCP tools that run them, use the brain there with the bearer token of `roadmap.brain.token`. Each start of the stdio MCP server also refreshes the digest files that the session hooks print (`devops brain memory pull`, #9697), but only for a URL in the config of the user. HTTPS only, or HTTP to a loopback address such as a port-forward. When it is unset, the commands use the store of `roadmap.state.url`, and with neither one the brain is `not configured`. Do not set it in the cluster: the jobs and the endpoint itself use the store (#9694, #11655)",
        default=None,
    )

    memory_push: Annotated[bool, Variable()] = Field(
        description="Whether a start of the stdio MCP server pushes the memory notes of Claude Code and Kilo to the endpoint of `roadmap.brain.url` (#11839). When it is true, `devops mcp serve` starts `devops brain memory push` as a detached process, at most one time in 15 minutes for each repository and only from the checkout of the last push that did not fail, so run the first push by hand. That push ends after 50 seconds. The notes then leave the workstation with no command of a person, each one after the local gate and as private. It counts only in the config of the user: the global config file, the file that `DEVOPS_CLI_CONFIG` names, or a variable. The config file of a repository cannot turn it on. When it is false, the server starts no push and sends no note",
        default=DEFAULT_ROADMAP_BRAIN_MEMORY_PUSH,
    )
    digest: Annotated[BrainDigestMode, Variable()] = Field(
        description="Whether the alternatives check reads the brain digest of an item before its model call (#4682, ADR 0071 item 1). `on` reads the near items of the entry of the item in the brain index of the Valkey of `roadmap.state.url`, with the date of each check, its verdict, its tool and the ADRs in force that reject the tool, at most 2,000 tokens, and adds them to the one request of the model as `brain`. A store that is not configured or does not answer, and an item with no entry, give an empty digest, and the check runs as before. `off` makes no read of the brain index",
        default=DEFAULT_ROADMAP_BRAIN_DIGEST,
    )
    mode: Annotated[RowMode, Variable()] = Field(
        description="Mode of the scheduled `brain-daily` workflow (`off`, `plan`, or `on`); starts in `plan` until the cluster drill passes",
        default=DEFAULT_ROADMAP_BRAIN_MODE,
    )
    daily_cap_usd: Annotated[float, Variable()] = Field(
        description="Hard daily USD spend ceiling across all model calls in `devops roadmap brain daily`",
        default=DEFAULT_ROADMAP_BRAIN_DAILY_CAP_USD,
        gt=0,
        le=DEFAULT_ROADMAP_BRAIN_DAILY_CAP_USD,
    )
    weekly_mode: Annotated[RowMode, Variable()] = Field(
        description="Mode of the scheduled `brain-weekly` workflow (`off`, `plan`, or `on`); starts in `plan`, and mode `on` requires a restore drill and 30 or more plan runs (#4693, ADR 0048)",
        default=DEFAULT_ROADMAP_BRAIN_WEEKLY_MODE,
    )
    weekly_cap_usd: Annotated[float, Variable()] = Field(
        description="Hard weekly USD spend ceiling across all model calls in `devops roadmap brain weekly` (#4693, ADR 0048)",
        default=DEFAULT_ROADMAP_BRAIN_WEEKLY_CAP_USD,
        gt=0,
        le=DEFAULT_ROADMAP_BRAIN_WEEKLY_CAP_USD,
    )
    weekly_enrich: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_WEEKLY_ENRICH,
        "Hard weekly cap on entries enriched from the fact cache in `brain-weekly` (#4693, ADR 0048)",
    )
    weekly_area_checks: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_WEEKLY_AREA_CHECKS,
        "Hard weekly cap on area tool checks in `brain-weekly` (#4693, ADR 0048)",
    )
    weekly_proposals: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_WEEKLY_PROPOSALS,
        "Hard weekly cap on proposals filed through `devops roadmap intake` in `brain-weekly` (#4693, ADR 0048)",
    )
    signals: Annotated[list[BrainSignalRow], Variable()] = Field(
        description="Catalog fact rows read by the weekly brain aggregate step (#4693)",
        default_factory=_default_brain_signals,
    )
    private_rules_path: Annotated[Path | None, Variable()] = Field(
        description="Path to the private gitleaks TOML rule file that the brain privacy gate loads to detect private domains and local rules (#9687). When unset, the gate reads the file of the hook `gitleaks-domain` (#11732). A file that is missing or holds no rule blocks public promotion (`public_allowed=False`)",
        default=None,
    )
    url_hosts: Annotated[list[str], Variable()] = Field(
        description="Hostnames that a URL in a brain entry may cite without triggering the `action` mark or job refusal in the brain privacy gate (#9687). Empty by default",
        default_factory=list,
    )
    entry_max_bytes: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_ENTRY_MAX_BYTES,
        "The most bytes of the body of one brain entry or proposal. A larger body is refused with the rule `schema` (#9691)",
    )
    variant_max_bytes: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_VARIANT_MAX_BYTES,
        "The most bytes of the body of one variant of a job topic. A larger body is refused with the rule `schema` (#9691)",
    )
    ws_per_day: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_WS_PER_DAY,
        "The most brain proposals that one workstation client sends in a day (a moving window of `limits`). A proposal over the cap is refused with the rule `cap:rate` (#9691)",
    )
    job_per_day: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_JOB_PER_DAY,
        "The most brain proposals that the jobs of one repository send in a day. A proposal over the cap is refused with the rule `cap:rate` (#9691)",
    )
    job_per_run: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_JOB_PER_RUN,
        "The most lesson proposals that one job run sends to the brain. A proposal over the cap is refused with the rule `cap:rate` (#9691)",
    )
    job_wrong_per_run: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_JOB_WRONG_PER_RUN,
        "The most `wrong` flags that one job run sends, apart from its lesson proposal. A flag over the cap is refused with the rule `cap:rate` (#11727)",
    )
    job_holdout_percent: Annotated[int, Variable()] = Field(
        description="The percentage of the stage and implement runs that get no brain digest, so the effect of the digest can be measured. A hash of the run picks them. `0` gives each run a digest, and `100` turns the digest off for all runs (#9695)",
        default=DEFAULT_ROADMAP_BRAIN_JOB_HOLDOUT_PERCENT,
        ge=0,
        le=100,
    )
    job_digest_max_tokens: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_JOB_DIGEST_MAX_TOKENS,
        "The most tokens of the brain digest that `prepare` writes for the agent of a stage or implement run. The digest holds whole entries only (#9695)",
    )
    job_prepare_seconds: Annotated[float, Variable()] = Field(
        description="The most seconds that `prepare` of a stage or implement run waits for the job digest of the brain store. After it the run goes on with an empty digest (#9695)",
        default=DEFAULT_ROADMAP_BRAIN_JOB_PREPARE_SECONDS,
        gt=0,
        le=DEFAULT_ROADMAP_BRAIN_JOB_PREPARE_SECONDS,
    )
    job_publish_seconds: Annotated[float, Variable()] = Field(
        description="The most seconds that `publish` of a stage or implement run takes to send the lesson and the `wrong` flags of the agent to the brain store. After it the run goes on and counts the proposals that it did not send (#9695)",
        default=DEFAULT_ROADMAP_BRAIN_JOB_PUBLISH_SECONDS,
        gt=0,
        le=DEFAULT_ROADMAP_BRAIN_JOB_PUBLISH_SECONDS,
    )
    pending_ws_max: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_PENDING_WS_MAX,
        "The most pending workstation proposals in the hash of one scope (`HLEN`). A proposal over the cap is refused with the rule `cap:pending_count` (#9691)",
    )
    pending_job_max: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_PENDING_JOB_MAX,
        "The most pending job proposals in the hash of one scope (`HLEN`). A proposal over the cap is refused with the rule `cap:pending_count` (#9691)",
    )
    pending_curator_max: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_PENDING_CURATOR_MAX,
        "The most pending curator proposals in the hash of one scope (`HLEN`). A proposal over the cap is refused with the rule `cap:pending_count` (#9691)",
    )
    entries_owner_max: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_ENTRIES_OWNER_MAX,
        "The most durable entries in the hash of the owner scope (`HLEN`). The writer function gives `refused_cap` for an entry over the cap (#9691)",
    )
    entries_repo_max: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_ENTRIES_REPO_MAX,
        "The most durable entries in the hash of one repository scope (`HLEN`). The writer function gives `refused_cap` for an entry over the cap (#9691)",
    )
    entries_bytes_max: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_ENTRIES_BYTES_MAX,
        "The most bytes of all durable entries (`MEMORY USAGE <key> SAMPLES 0`, summed over the scopes of `service.repos` and the owner scope) (#9691)",
    )
    entries_owner_bytes_max: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_ENTRIES_OWNER_BYTES_MAX,
        "The most bytes of the hash of durable entries of the owner scope (#9691)",
    )
    entries_repo_bytes_max: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_ENTRIES_REPO_BYTES_MAX,
        "The most bytes of the hash of durable entries of one repository scope (#9691)",
    )
    pending_ws_bytes_max: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_PENDING_WS_BYTES_MAX,
        "The most bytes of all pending workstation proposals, summed over the scopes (#9691)",
    )
    pending_ws_scope_bytes_max: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_PENDING_WS_SCOPE_BYTES_MAX,
        "The most bytes of the pending workstation proposals of one scope (#9691)",
    )
    pending_job_bytes_max: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_PENDING_JOB_BYTES_MAX,
        "The most bytes of all pending job proposals, summed over the scopes (#9691)",
    )
    pending_job_scope_bytes_max: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_PENDING_JOB_SCOPE_BYTES_MAX,
        "The most bytes of the pending job proposals of one scope (#9691)",
    )
    pending_curator_bytes_max: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_PENDING_CURATOR_BYTES_MAX,
        "The most bytes of all pending curator proposals, summed over the scopes (#9691)",
    )
    total_bytes_max: Annotated[int, Variable()] = _brain_cap(
        DEFAULT_ROADMAP_BRAIN_TOTAL_BYTES_MAX,
        "The most bytes of all brain hashes that the caps measure. A write that takes the sum over it is refused with the rule `cap:total` (#9691)",
    )
    tier_timeout_seconds: Annotated[float, Variable()] = Field(
        description="The most seconds that one tier of a brain read (entries, index, docs) waits for its store. The limit goes to the client of the tier, so the socket stops the call. A tier that waits longer is `unavailable` and the read goes on with the other tiers. It must be below `server_budget_seconds` (#9692)",
        default=DEFAULT_ROADMAP_BRAIN_TIER_TIMEOUT_SECONDS,
        gt=0,
    )
    embed_timeout_seconds: Annotated[float, Variable()] = Field(
        description="The most seconds that the embedding call of a brain read waits for the embedding route. It must be below `server_budget_seconds` (#9692)",
        default=DEFAULT_ROADMAP_BRAIN_EMBED_TIMEOUT_SECONDS,
        gt=0,
    )
    server_budget_seconds: Annotated[float, Variable()] = Field(
        description="The most seconds that one brain read takes in all. The tiers run in parallel inside this budget (#9692)",
        default=DEFAULT_ROADMAP_BRAIN_SERVER_BUDGET_SECONDS,
        gt=0,
    )
    decision_k: Annotated[int, Variable()] = Field(
        description="The most archived decisions that one brain search takes: the passages of the Decisions and Rejected alternatives sections of the archived OpenSpec changes. They join the one ranked list, which shows 10 hits (#9698)",
        default=DEFAULT_ROADMAP_BRAIN_DECISION_K,
        ge=1,
        le=10,
    )
    dense: Annotated[bool, Variable()] = Field(
        description="Whether the entries tier of a brain read adds the dense arm: it embeds each entry at load time through the embedding caches and fuses the two lists with reciprocal rank fusion. Off by default. The eval arm of #5496 decides when it goes on (#9692)",
        default=DEFAULT_ROADMAP_BRAIN_DENSE,
    )
    collapse_duplicates: Annotated[bool, Variable()] = Field(
        description="Whether a brain read joins each entry that shares at least 80 % of its words with a better hit into that hit, which names the ids that it took in as `duplicates`. Off by default. The eval arm of #5496 decides when it goes on (#9692)",
        default=DEFAULT_ROADMAP_BRAIN_COLLAPSE_DUPLICATES,
    )
    group_by_file: Annotated[bool, Variable()] = Field(
        description="Whether a brain read joins the entries that cite the same file (the first `path:` link) into the best of them, which names the ids that it took in as `grouped`. Off by default. The eval arm of #5496 decides when it goes on (#9692)",
        default=DEFAULT_ROADMAP_BRAIN_GROUP_BY_FILE,
    )

    @model_validator(mode="after")
    def _tier_limits_below_budget(self) -> RoadmapBrainConfig:
        """A tier limit that is not below the budget of the server cannot stop a stalled tier in time."""
        for name in ("tier_timeout_seconds", "embed_timeout_seconds"):
            if getattr(self, name) >= self.server_budget_seconds:
                raise ValueError(
                    f"roadmap.brain.{name} must be below roadmap.brain.server_budget_seconds"
                )
        return self


class RoadmapInboxConfig(BaseModel):
    """The two ages of `devops roadmap inbox` (#3494)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    draft_days: int = Field(
        default=DEFAULT_ROADMAP_INBOX_DRAFT_DAYS,
        ge=1,
        description="The age in days at which the inbox lists a draft of a job with no failed check. A newer draft with no failed check is not listed.",
    )
    wait_days: int = Field(
        default=DEFAULT_ROADMAP_INBOX_WAIT_DAYS,
        ge=1,
        description="The age in days at which the inbox marks a line as old.",
    )


class RoadmapIntakeConfig(RowCadenceConfig, _EvaluateSettingsMixin):
    """What `devops roadmap intake` asks of its models (#4298), and the cadence of the intake row
    of the Service (#5470)."""

    _EVALUATE_SETTING: ClassVar[str] = "roadmap.intake.evaluate"

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    interval_minutes: Annotated[int, Variable()] = _interval_minutes(
        DEFAULT_ROADMAP_INTAKE_INTERVAL_MINUTES
    )
    call_timeout_s: Annotated[int, Variable()] = Field(
        description="Per-request HTTP timeout in seconds for intake proposal requests (#8395, #12389); a call passes at most the rest of the total budget to each of its model requests",
        default=DEFAULT_ROADMAP_INTAKE_CALL_TIMEOUT_S,
        ge=1,
    )
    max_attempts: Annotated[int, Variable()] = Field(
        description="Maximum attempts for a proposal call failing with a retryable 5xx status (#8395)",
        default=DEFAULT_ROADMAP_INTAKE_MAX_ATTEMPTS,
        ge=1,
    )
    backoff_s: Annotated[int, Variable()] = Field(
        description="Delay in seconds between retryable gateway 5xx attempts in intake (#8395)",
        default=DEFAULT_ROADMAP_INTAKE_BACKOFF_S,
        ge=1,
    )
    total_timeout_s: Annotated[int, Variable()] = Field(
        description="Time budget in seconds for the proposal calls of one issue; no call starts after it, and the embedding call does not count (#8395, #11229, #12389)",
        default=DEFAULT_ROADMAP_INTAKE_TOTAL_TIMEOUT_S,
        ge=1,
    )


class RoadmapOpenConfig(RowCadenceConfig):
    """What the row open of the Service does (#5974), and the cadence of that row."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    interval_minutes: Annotated[int, Variable()] = _interval_minutes(
        DEFAULT_ROADMAP_OPEN_INTERVAL_MINUTES
    )

    mode: Annotated[RowMode, Variable()] = Field(
        description="What the row open of the Service does with a pushed branch that the job record of an open item names and that has no pull request (#5974). `off` sends no request. `plan` logs each branch that the row would open, and writes nothing. `on` runs the open step for each branch: the step gives a title that ships the diff, sets the labels, and opens the draft pull request. The command `devops roadmap step open` acts in every mode",
        default=DEFAULT_ROADMAP_OPEN_MODE,
    )


class RoadmapFixConflictConfig(RowCadenceConfig, _EvaluateSettingsMixin):
    """The cadence, modes, and limits of the fix_conflict step and row (#5019, #5028)."""

    _EVALUATE_SETTING: ClassVar[str] = "roadmap.fix_conflict.evaluate"

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    interval_minutes: Annotated[int, Variable()] = _interval_minutes(
        DEFAULT_ROADMAP_FIX_CONFLICT_INTERVAL_MINUTES
    )
    mode: Annotated[RowMode, Variable()] = Field(
        default=DEFAULT_ROADMAP_FIX_CONFLICT_MODE,
        description="What the watch row does for an open pull request with a conflict (#5028): 'off', 'plan', or 'on'.",
    )
    tier1_mode: Annotated[RowMode, Variable()] = Field(
        default=DEFAULT_ROADMAP_FIX_CONFLICT_TIER1_MODE,
        description=(
            "Mode for conflict fixes (tier 1 rules plus the model conflict step for remaining "
            "paths when 'on'): 'off', 'plan', or 'on'."
        ),
    )
    soft_cap_rounds: Annotated[int, Variable()] = Field(
        default=DEFAULT_ROADMAP_FIX_CONFLICT_SOFT_CAP,
        description="Soft cap of fix rounds for each pull request.",
        ge=1,
    )
    hard_cap_rounds: Annotated[int, Variable()] = Field(
        default=DEFAULT_ROADMAP_FIX_CONFLICT_HARD_CAP,
        description="Hard cap of fix rounds for each pull request.",
        ge=1,
    )
    token_budget: Annotated[int, Variable()] = Field(
        default=DEFAULT_ROADMAP_FIX_CONFLICT_TOKEN_BUDGET,
        description="Maximum new tokens per fix-conflict Job (#5028).",
        ge=1,
    )
    max_wait_minutes: Annotated[int, Variable()] = Field(
        default=DEFAULT_ROADMAP_FIX_CONFLICT_MAX_WAIT_MINUTES,
        description="Maximum minutes a waiting fix-conflict Job holds a model slot before deletion (#5028).",
        ge=1,
    )


class RoadmapFixChecksConfig(_EvaluateSettingsMixin):
    """What one run of the step `fix-checks` may spend (#5971), and what the watch row does with a
    bot pull request that fails a check (#5027)."""

    _EVALUATE_SETTING: ClassVar[str] = "roadmap.fix_checks.evaluate"

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    mode: Annotated[RowMode, Variable()] = Field(
        description="What the watch row of the Service does with a bot pull request whose required check fails, when the name of the check gives the class test, lint or types (#5027, ADR 0048). `off` starts no Job. `plan` starts one fix-checks Job from CronJob devops-cli-runner that runs `devops roadmap step fix-checks` without `--confirm`: the Job logs the action that it would take and writes nothing. `on` starts the Job with `--confirm`, so it repairs the check and pushes. A fix Job counts against `roadmap.model_jobs` and goes before a new implement or stage Job. The mode also rules the ready path of a delivery draft that a fix Job repaired or whose implement Job ended at the draft (#6559): `off` and `plan` leave the draft a draft, and only `on` marks it ready",
        default=DEFAULT_ROADMAP_FIX_CHECKS_MODE,
    )

    max_wait_minutes: Annotated[int, Variable()] = Field(
        description="The longest time that a fix-checks Job waits suspended for a place of `roadmap.model_jobs` (#6018). The watch row of each repository deletes a waiting fix Job that is older, also the Job of a repository that left `service.repos`, and writes a log line. Such a Job holds no place. Keep it above 240, the cap of the deadline of a running model Job, so that a working watch row resumes each fix Job first",
        default=DEFAULT_ROADMAP_FIX_CHECKS_MAX_WAIT_MINUTES,
        ge=1,
    )

    soft_cap_rounds: Annotated[int, Variable()] = Field(
        description="The soft cap of the rounds of the step fix-checks (#9492). The decision point `implement.repair_rounds` extends a round while the errors of the failed check fall. No value passes the hard cap of 5 rounds",
        default=DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS,
        ge=1,
    )


class RoadmapRenovateRepairConfig(BaseModel):
    """What the watch row does with a Renovate pull request whose checks stay red."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    mode: Annotated[RowMode, Variable()] = Field(
        description="What the watch row of the Service does with a Renovate pull request that is older than `wait_hours` and whose checks fail. `off` does nothing. `plan` logs the issue that it would file and writes nothing. `on` files one `fix(deps)` issue for the update, which intake places as any other issue, and closes it when the pull request is no longer open and no work on the issue started. The row changes no pull request of Renovate",
        default=DEFAULT_ROADMAP_RENOVATE_REPAIR_MODE,
    )
    wait_hours: Annotated[int, Variable()] = Field(
        description="The age in hours of a Renovate pull request before its failed checks give an issue. Most failures end earlier, when the failed jobs run again or Renovate rebases the branch",
        default=DEFAULT_ROADMAP_RENOVATE_REPAIR_WAIT_HOURS,
        ge=1,
    )
    max_per_day: Annotated[int, Variable()] = Field(
        description="The most issues for Renovate updates that the watch row files in 24 hours for each repository",
        default=DEFAULT_ROADMAP_RENOVATE_REPAIR_MAX_PER_DAY,
        ge=0,
    )
    max_open: Annotated[int, Variable()] = Field(
        description="The most open issues for Renovate updates that the watch row leaves in each repository",
        default=DEFAULT_ROADMAP_RENOVATE_REPAIR_MAX_OPEN,
        ge=0,
    )


class RoadmapReviewConfig(_EvaluateSettingsMixin):
    """What the step `review` does and may spend (#5969)."""

    _EVALUATE_SETTING: ClassVar[str] = "roadmap.review.evaluate"

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    toolset: Annotated[JobToolset, Variable()] = Field(
        description="The tools of a review step: `base` is the tools that the job holds today",
        default=DEFAULT_ROADMAP_JOB_TOOLSET,
    )
    mode: Annotated[RowMode, Variable()] = Field(
        description="What the step `devops roadmap step review` does (ADR 0048). `off` sends no request. `plan` reads the facts of the pull request, asks two reviewers when the facts leave the verdict open (in the review Job also with runs that read the clone: a search for a plan, two runs of the reviewer of defects for a pull request with code, and a confirm run for both), logs the verdict and the action, and writes nothing, also with `--confirm`. `on` with `--confirm` writes the verdict label and one COMMENT review for each reviewer and takes the next action: mark the draft ready, leave the due fix, or close the pull request and return the item. In `on`, only a head that passed its reviews gets the ready mark",
        default=DEFAULT_ROADMAP_REVIEW_MODE,
    )
    rounds: Annotated[int, Variable()] = Field(
        description="The most failed rounds of the step review on one pull request. A verdict other than mergeable is a failed round. A draft with this many failed rounds gets no fix, and its item stops for a person. The settings load refuses a value above 4 times the default",
        default=DEFAULT_ROADMAP_REVIEW_ROUNDS,
        ge=1,
        le=CONST_ROADMAP_LIMIT_CEILING_FACTOR * DEFAULT_ROADMAP_REVIEW_ROUNDS,
    )
    token_budget: Annotated[int, Variable()] = Field(
        description="The most new tokens that each reviewer of one review may use, summed over the attempts of its structured reply. Before the call the step counts the tokens of the request, and at the cap it stops with the class `limit_reached` and names this setting. Each run with read tools of a review stops at this count too: it holds all the tokens of the requests and replies of the run",
        default=DEFAULT_ROADMAP_REVIEW_TOKEN_BUDGET,
        ge=1,
    )
    infra_wait_hours: Annotated[int, Variable()] = Field(
        description="The hours that the step review waits on a head whose only failed checks are of CI infrastructure. Each wait logs one line. With `--confirm` in the mode `on`, the step records the time of the first wait of the head, and after this many hours it comments once that a person must run the check again, and gives no verdict",
        default=DEFAULT_ROADMAP_REVIEW_INFRA_WAIT_HOURS,
        ge=1,
    )


class RoadmapIncidentTriggersConfig(BaseModel):
    """Thresholds that start a postmortem-style incident section in the project review (#4714)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    burn_rate: Annotated[float, Variable()] = Field(
        description="The 1 h SLO burn rate (x) at or above which an incident starts when held for `burn_rate_hours` with at least `min_events` events in the window (owner value 2026-11-11: 14.4)",
        default=DEFAULT_ROADMAP_PROJECT_REVIEW_BURN_RATE_TRIGGER,
        gt=0,
    )
    burn_rate_hours: Annotated[float, Variable()] = Field(
        description="The hours an SLO burn rate must stay at or above `burn_rate` to start an incident (owner value 2026-11-11: 1.0)",
        default=DEFAULT_ROADMAP_PROJECT_REVIEW_BURN_RATE_HOURS,
        gt=0,
    )
    min_events: Annotated[int, Variable()] = Field(
        description="The minimum total events in an SLO window required before burn-rate or budget-used triggers fire; fewer events mark the SLO `low sample` (owner value 2026-11-11: 20)",
        default=DEFAULT_ROADMAP_PROJECT_REVIEW_MIN_EVENTS,
        ge=1,
    )
    budget_used_percent: Annotated[float, Variable()] = Field(
        description="The percentage of an SLO error budget used in the window at or above which an incident starts when the SLO holds at least `min_events` events (owner value 2026-11-11: 50.0)",
        default=DEFAULT_ROADMAP_PROJECT_REVIEW_BUDGET_USED_PERCENT,
        gt=0,
        le=100,
    )
    critical_alert_minutes: Annotated[float, Variable()] = Field(
        description="The firing minutes of a critical alert or `NodeNotReady` series in the review window at or above which an incident starts (owner value 2026-11-11: 30.0)",
        default=DEFAULT_ROADMAP_PROJECT_REVIEW_ALERT_MINUTES,
        gt=0,
    )
    revert_on_main: Annotated[bool, Variable()] = Field(
        description="Whether a revert commit on `main` in the review window starts an incident section (owner value 2026-11-11: true)",
        default=DEFAULT_ROADMAP_PROJECT_REVIEW_REVERT_ON_MAIN,
    )


class RoadmapIncidentJobTriggersConfig(BaseModel):
    """Incident trigger settings of the Service incident job (#5477, docs/guidelines/sre.md)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    burn_rate: Annotated[float, Variable()] = Field(
        description="1h SLO burn rate (x) at or above which an incident fires when held for `burn_rate_hours` with >= `min_events` events",
        default=DEFAULT_ROADMAP_INCIDENT_BURN_RATE,
        gt=0,
    )
    burn_rate_hours: Annotated[float, Variable()] = Field(
        description="Minimum hours an SLO burn rate must stay at or above `burn_rate`",
        default=DEFAULT_ROADMAP_INCIDENT_BURN_RATE_HOURS,
        gt=0,
    )
    min_events: Annotated[int, Variable()] = Field(
        description="Minimum total events required before SLO burn-rate or budget triggers fire",
        default=DEFAULT_ROADMAP_INCIDENT_MIN_EVENTS,
        ge=1,
    )
    budget_used_percent: Annotated[float, Variable()] = Field(
        description="Percentage of 28-day SLO error budget used at or above which an incident fires",
        default=DEFAULT_ROADMAP_INCIDENT_BUDGET_USED_PERCENT,
        gt=0,
        le=100,
    )
    critical_alert_minutes: Annotated[float, Variable()] = Field(
        description="Minimum active minutes of an unsilenced critical alert or NodeNotReady alert",
        default=DEFAULT_ROADMAP_INCIDENT_CRITICAL_ALERT_MINUTES,
        gt=0,
    )
    warning_alert_minutes: Annotated[float, Variable()] = Field(
        description="Minimum active minutes of an unsilenced warning alert before a ticket issue is filed",
        default=DEFAULT_ROADMAP_INCIDENT_WARNING_ALERT_MINUTES,
        gt=0,
    )
    red_required_check: Annotated[bool, Variable()] = Field(
        description="Whether a failed required check on `main` opens an incident issue",
        default=DEFAULT_ROADMAP_INCIDENT_RED_REQUIRED_CHECK,
    )
    revert_on_main: Annotated[bool, Variable()] = Field(
        description="Whether a revert commit on `main` opens an incident issue",
        default=DEFAULT_ROADMAP_INCIDENT_REVERT_ON_MAIN,
    )


class RoadmapIncidentConfig(RowCadenceConfig):
    """Settings of the incident triggers: the Service row `incident` (#5477) and the step
    `devops roadmap step incident` of CronJob `roadmap-incident` (#9469)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    mode: Annotated[RowMode, Variable()] = Field(
        description="Mode of the Service row `incident` and of `devops roadmap step incident` (`off`, `plan`, or `on`); starts in `plan`",
        default=DEFAULT_ROADMAP_INCIDENT_MODE,
    )
    interval_minutes: Annotated[int, Variable()] = _interval_minutes(
        DEFAULT_ROADMAP_INCIDENT_INTERVAL_MINUTES
    )
    alertmanager_url: Annotated[ServiceUrlStr | None, Variable()] = Field(
        description="Base URL of Alertmanager API v2, whose active alerts and silences `devops roadmap step incident` reads. `prepare` of the stage job also reads the firing state of an alert issue here, so the stage pod needs TCP 9093 egress to Alertmanager and the monitoring ingress policy must admit its labels (#10319). When this setting or the read fails, the stage job ends the item as `ci_infra` and plans no change",
        default=None,
    )
    env_tree_repo: Annotated[str | None, Variable()] = Field(
        description="Environment tree repository (`owner/name`) whose `k8s/` commits feed incident timelines",
        default=None,
    )
    issue_repo: Annotated[str | None, Variable()] = Field(
        description="The repository (`owner/name`) in which `devops roadmap step incident` files the issues of cluster alerts. `service.repos` must hold it, because the Service has write access to its managed repositories only; else the step stops with an error. An alert that has an open issue in the first repository of `service.repos` keeps that issue and gets no second one. The issue of a `CIJobTimeOverBudget` alert and the triggers of a repository stay in their own repository. Unset, the first repository of `service.repos` gets each issue (#11281)",
        default=None,
    )
    triggers: RoadmapIncidentJobTriggersConfig = Field(
        description="Incident trigger thresholds with SRE guideline defaults",
        default_factory=RoadmapIncidentJobTriggersConfig,
    )
    commander: Annotated[str | None, Variable()] = Field(
        description="The GitHub login of the incident commander (docs/guidelines/sre.md, Incident response). A new incident issue gets this login as its assignee, so GitHub notifies the commander. When a page of a class finds an open incident issue with no assignee, the job adds this login to it. GitHub refuses a new issue with HTTP 422 when it cannot assign the login in the repository, so the job checks the login first. When GitHub cannot assign it, the job adds no assignee and logs a warning, and a new issue opens with no assignee. Unset, the job assigns nobody (#9469, #9613)",
        default=None,
    )

    @field_validator("issue_repo")
    @classmethod
    def _issue_repo_is_a_repository(cls, value: str | None) -> str | None:
        """The value is `owner/name` (`RepoRef`)."""
        if value is not None:
            _check_repository_names([value], "roadmap.incident.issue_repo")
        return value

    @field_validator("commander")
    @classmethod
    def _commander_is_a_login(cls, value: str | None) -> str | None:
        """A GitHub login is one name segment with no dot, as an owner of
        `service.github_app.installation_ids` is."""
        from devops_cli.github.repo_ref import is_name_segment

        if value is not None and (not is_name_segment(value) or "." in value):
            raise ValueError(f"commander {value!r} is no GitHub login")
        return value


class RoadmapProjectReviewConfig(BaseModel):
    """What the project review `devops roadmap review run` reads (#6615)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    namespaces: Annotated[list[NamespaceStr], Variable()] = Field(
        description="The namespaces that every project review reads, for a setup that has no namespace label. A list in this setting applies to every review, and no review then reads the labels. Empty by default: each review then reads, once, the namespaces that carry the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` of its repository (ADR 0022). Each `rows` fact of the catalog that groups or joins by `namespace` or `pod` reads only the namespaces of the review: the placeholder `{namespaces}` gives the names joined with `|`. The SRE error timeline and the Service capacity read the same namespaces. A `scalar` fact can count the workloads of all namespaces. A `rows` fact gives `error` when a row holds a namespace label outside the namespaces of the review, or a workload label such as `pod` and no `namespace`. A failed read of the labels makes each fact that holds the placeholder `error`. A review with no namespace from the setting and from the labels skips each such fact, and its SRE section reads no error line. The settings load refuses a name that is not an RFC 1123 label",
        default_factory=list,
    )
    incident_triggers: RoadmapIncidentTriggersConfig = Field(
        description="Thresholds that start a postmortem-style incident section in the project review (#4714)",
        default_factory=RoadmapIncidentTriggersConfig,
    )
    narrative_max_cost_usd: Annotated[float, Variable()] = Field(
        description="Maximum allowed estimated USD cost for a single project review narrative run (#4726)",
        default=DEFAULT_PROJECT_REVIEW_NARRATIVE_MAX_COST_USD,
        gt=0,
    )
    job_deadline_seconds: Annotated[float, Variable()] = Field(
        description="Run deadline in seconds for the project review job; model timeout stays strictly shorter (#4726)",
        default=DEFAULT_PROJECT_REVIEW_JOB_DEADLINE_SECONDS,
        gt=0,
    )
    due_limit: Annotated[int, Variable()] = Field(
        description="Maximum number of due weekly project reviews to run in one scheduled execution (ADR 0048; #4736)",
        default=DEFAULT_PROJECT_REVIEW_DUE_LIMIT,
        ge=1,
        le=CONST_ROADMAP_LIMIT_CEILING_FACTOR * DEFAULT_PROJECT_REVIEW_DUE_LIMIT,
    )
    review_timeout_seconds: Annotated[int, Variable()] = Field(
        description="Per-review timeout in seconds (clone, review, and publish) for one project review run (ADR 0048; #4736)",
        default=DEFAULT_PROJECT_REVIEW_TIMEOUT_SECONDS,
        ge=60,
        le=int(DEFAULT_PROJECT_REVIEW_JOB_DEADLINE_SECONDS) - 300,
    )
    toil_minutes: Annotated[float | None, Variable()] = Field(
        description="Estimated minutes per hand step used to compute weekly toil hours in the project review (#7350). Unset by default so missing hours report a reason instead of guessing",
        default=None,
        gt=0,
    )


class RoadmapRefineConfig(RowCadenceConfig, _EvaluateSettingsMixin):
    """The cadence of the refine row of the Service (#5470)."""

    _EVALUATE_SETTING: ClassVar[str] = "roadmap.refine.evaluate"

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    interval_minutes: Annotated[int, Variable()] = _interval_minutes(
        DEFAULT_ROADMAP_REFINE_INTERVAL_MINUTES
    )
    branch_runs: Annotated[int, Variable()] = Field(
        description="How many proposal runs the Workflow of one item makes at the same time, 1 to 4 (#11390, AW-J5). With a value above 1, the container `agent` makes the runs, and the container `judge` compares the proposals that pass the checks of code and takes one. The runs of a Workflow hold one slot of the lane `refine` together, so a higher value needs fewer slots in `k8s/devops/configmap-roadmap-limits.yaml`. The default 1 makes no comparison. A round in one process makes 1 run",
        default=DEFAULT_ROADMAP_BRANCH_RUNS,
        ge=1,
        le=CONST_ROADMAP_LIMIT_CEILING_FACTOR,
    )
    max_tries: Annotated[int, Variable()] = Field(
        default=CONST_ROADMAP_REFINE_MAX_TRIES,
        description="The most rounds that try an item whose job fails on the same body before refine extends the tries while the open findings of the review fall (#9116). A set value pins the soft cap above `soft_cap_defaults.json`. No value passes the hard ceiling of 5 tries",
        ge=1,
        le=CONST_ROADMAP_REFINE_MAX_TRIES_CEILING,
    )


class RoadmapMcpConfig(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    timeout_seconds: Annotated[float, Variable()] = Field(
        description="The timeout in seconds for a remote MCP tool call",
        default=DEFAULT_ROADMAP_MCP_TIMEOUT_SECONDS,
        gt=0,
    )


class RoadmapResearchConfig(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    max_calls_per_run: Annotated[int, Variable()] = Field(
        description="The most ask-mode research tool calls one roadmap run may make",
        default=DEFAULT_ROADMAP_RESEARCH_MAX_CALLS_PER_RUN,
        ge=1,
    )
    answer_expiry_days: Annotated[int, Variable()] = Field(
        description="The days a research answer stays fresh in the index before a refresh",
        default=DEFAULT_ROADMAP_RESEARCH_ANSWER_EXPIRY_DAYS,
        ge=1,
    )


class RoadmapResolveConfig(_EvaluateSettingsMixin):
    """The schedule, mode, and limits of `devops roadmap resolve` (#4808, #4809, ADR 0048)."""

    _EVALUATE_SETTING: ClassVar[str] = "roadmap.resolve.evaluate"

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    mode: Annotated[RowMode, Variable()] = Field(
        description="Mode of the scheduled `roadmap-resolve` workflow (`off`, `plan`, or `on`); starts in `plan` until the gold-set gate passes",
        default=DEFAULT_ROADMAP_RESOLVE_MODE,
    )
    limit: Annotated[int, Variable()] = Field(
        description="Maximum number of eligible items processed per scheduled `roadmap-resolve` run",
        default=DEFAULT_ROADMAP_RESOLVE_LIMIT,
        ge=1,
    )
    github_token_file: Annotated[Path | None, Variable()] = Field(
        description=(
            "The file that holds the read-only GitHub token of the `roadmap-resolve` pod, which "
            "the init container of its WorkflowTemplate writes. The process gives that token to "
            "its `gh` and `git` children, so the main container holds no App key. Empty: the "
            "process uses the token of `gh auth token`"
        ),
        default=None,
    )
    max_questions: Annotated[int, Variable()] = Field(
        description="The most open questions of one item that one run of `devops roadmap resolve` answers, in the order of the item. A later question waits for a later run. The settings load refuses a value above 4 times the default",
        default=DEFAULT_ROADMAP_RESOLVE_MAX_QUESTIONS,
        ge=1,
        le=CONST_ROADMAP_LIMIT_CEILING_FACTOR * DEFAULT_ROADMAP_RESOLVE_MAX_QUESTIONS,
    )
    max_tool_calls: Annotated[int, Variable()] = Field(
        description="The most model requests, and the most tool calls, of the answer run of one item. A run that reaches the limit stops, and the item gets no answer in that run. The settings load refuses a value above 4 times the default",
        default=DEFAULT_ROADMAP_RESOLVE_MAX_TOOL_CALLS,
        ge=1,
        le=CONST_ROADMAP_LIMIT_CEILING_FACTOR * DEFAULT_ROADMAP_RESOLVE_MAX_TOOL_CALLS,
    )
    max_tokens: Annotated[int, Variable()] = Field(
        description="The most tokens of the answer run of one item. A run that reaches the limit stops, and the item gets no answer in that run. The settings load refuses a value above 4 times the default",
        default=DEFAULT_ROADMAP_RESOLVE_MAX_TOKENS,
        ge=1,
        le=CONST_ROADMAP_LIMIT_CEILING_FACTOR * DEFAULT_ROADMAP_RESOLVE_MAX_TOKENS,
    )
    run_cap_usd: Annotated[float, Variable()] = Field(
        description="The most USD that one run of `devops roadmap resolve` spends on model calls. The run stops before a model call that would take its spend above the cap. It is a hard ceiling (ADR 0048): the settings load refuses a value above the default, so a higher cap is a pull request that gives the spend for each success",
        default=DEFAULT_ROADMAP_RESOLVE_RUN_CAP_USD,
        gt=0,
        le=DEFAULT_ROADMAP_RESOLVE_RUN_CAP_USD,
    )


class RoadmapSplitConfig(BaseModel):
    """The mode of `devops roadmap split` (#8629, ADR 0049)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    mode: Annotated[RowMode, Variable()] = Field(
        description="Mode of `devops roadmap split` (`off`, `plan`, or `on`); starts in `plan` (ADR 0049)",
        default=DEFAULT_ROADMAP_SPLIT_MODE,
    )


class RoadmapPagesHealthConfig(BaseModel):
    """What the step `pages-health` does (#5154)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    mode: Annotated[RowMode, Variable()] = Field(
        description=(
            "Mode of `devops roadmap step pages-health` (`off`, `plan`, or `on`). "
            "`off` sends no request; `plan` inspects Pages health without writing; "
            "`on` reconciles finding issues when `--confirm` is passed"
        ),
        default=DEFAULT_ROADMAP_PAGES_HEALTH_MODE,
    )


class RoadmapDocsAuditConfig(BaseModel):
    """What the step `docs-audit` does (#5155)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    mode: Annotated[RowMode, Variable()] = Field(
        description=(
            "Mode of `devops roadmap step docs-audit` (`off`, `plan`, or `on`). "
            "`off` sends no request; `plan` inspects repository docs without writing; "
            "`on` reconciles finding issues when `--confirm` is passed"
        ),
        default=DEFAULT_ROADMAP_DOCS_AUDIT_MODE,
    )
    prose_claim_limit: Annotated[int, Variable()] = Field(
        description=(
            "Maximum number of prose-only documentation claims evaluated per docs-audit run "
            "through the `docs.prose_claim` decision point; the window rotates weekly (#8648)"
        ),
        default=DEFAULT_ROADMAP_DOCS_AUDIT_PROSE_CLAIM_LIMIT,
        ge=1,
    )


class RoadmapTaskAlertsConfig(BaseModel):
    """What the task job does with an alert issue and may spend on one (#12183)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    mode: Annotated[AlertRunMode, Variable()] = Field(
        description=(
            "Mode of the investigation of an alert issue by the task job (`off`, `shadow`, or "
            "`on`). `off` starts no run; `shadow` runs and writes the result to the log only; `on` "
            "writes one comment on the issue, and refine waits for it. A run starts only for an "
            "issue of a private repository"
        ),
        default=DEFAULT_ROADMAP_TASK_ALERTS_MODE,
    )
    token_budget: Annotated[int, Variable()] = Field(
        description="The most new tokens that one investigation may use; cached input does not count",
        default=DEFAULT_ROADMAP_TASK_ALERTS_TOKEN_BUDGET,
        ge=1,
    )
    time_limit_minutes: Annotated[int, Variable()] = Field(
        description="The most minutes that one investigation may take",
        default=DEFAULT_ROADMAP_TASK_ALERTS_TIME_LIMIT_MINUTES,
        ge=1,
    )
    max_runs_per_day: Annotated[int, Variable()] = Field(
        description="The most investigations of one repository in 24 hours",
        default=DEFAULT_ROADMAP_TASK_ALERTS_MAX_RUNS_PER_DAY,
        ge=0,
    )


class RoadmapTaskConfig(BaseModel):
    """What the row `task` does and may spend (#10748)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    mode: Annotated[RowMode, Variable()] = Field(
        description=(
            "Mode of the row `task` and of `devops roadmap step task` (`off`, `plan`, or `on`). "
            "`off` creates no Workflow; `plan` and `on` create one Workflow for one due "
            "`type/task` item. The command runs the read-only agent in `on` and ends with its "
            "verdict or `stopped`; in `off` and `plan` it ends `planned` with no model call. "
            "In `on` it then writes the evidence comment and the actions of the reply"
        ),
        default=DEFAULT_ROADMAP_TASK_MODE,
    )
    token_budget: Annotated[int, Variable()] = Field(
        description="The most new tokens that the agent of one task run may use; cached input does not count",
        default=DEFAULT_ROADMAP_TASK_TOKEN_BUDGET,
        ge=1,
    )
    time_limit_minutes: Annotated[int, Variable()] = Field(
        description="The most minutes that one task run may take",
        default=DEFAULT_ROADMAP_TASK_TIME_LIMIT_MINUTES,
        ge=1,
    )
    read_max_chars: Annotated[int, Variable()] = Field(
        description=(
            "The most characters of one answer of a GitHub read tool of the task agent "
            "(`read_issue`, `read_pull_request`, `search_issues`). A longer answer is cut and "
            "says so"
        ),
        default=DEFAULT_ROADMAP_TASK_READ_MAX_CHARS,
        ge=1,
    )
    max_actions: Annotated[int, Variable()] = Field(
        description="The most actions of one reply that the publish step makes. It skips the rest",
        default=DEFAULT_ROADMAP_TASK_MAX_ACTIONS,
        ge=0,
    )
    page_fetch_max: Annotated[int, Variable()] = Field(
        description="The most page fetches of the `fetch_page` tool of one task run",
        default=DEFAULT_ROADMAP_TASK_PAGE_FETCH_MAX,
        ge=1,
    )
    max_search_queries: Annotated[int, Variable()] = Field(
        description="The most web searches of the `search_web` tool of one task run",
        default=DEFAULT_ROADMAP_TASK_MAX_SEARCH_QUERIES,
        ge=1,
    )
    alerts: RoadmapTaskAlertsConfig = Field(
        description="The investigation of alert issues",
        default_factory=RoadmapTaskAlertsConfig,
    )


class RoadmapUsageErrorsConfig(BaseModel):
    """What the scheduled step `usage-errors` does (#8887)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    mode: Annotated[RowMode, Variable()] = Field(
        description=(
            "Mode of `devops roadmap step usage-errors` (`off`, `plan`, or `on`). "
            "`off` sends no request; `plan` ranks Loki usage errors without writing; "
            "`on` reconciles finding issues when `--confirm` is passed"
        ),
        default=DEFAULT_ROADMAP_USAGE_ERRORS_MODE,
    )


class RoadmapFindingIssuesConfig(BaseModel):
    """Hard per-repository caps for `devops roadmap finding-issues` (ADR 0048, #8890)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    issue_limit: Annotated[int, Variable()] = Field(
        description=(
            "The most new finding issues one run files per repository, with no bonus for "
            "completed issues. The settings load refuses a value above 4 times the default"
        ),
        default=DEFAULT_ROADMAP_FINDING_ISSUES_ISSUE_LIMIT,
        ge=1,
        le=CONST_ROADMAP_LIMIT_CEILING_FACTOR * DEFAULT_ROADMAP_FINDING_ISSUES_ISSUE_LIMIT,
    )
    weekly_issue_limit: Annotated[int, Variable()] = Field(
        description=(
            "The most new finding issues filed in a repository over 7 days across all finding "
            "jobs. The settings load refuses a value above 4 times the default"
        ),
        default=DEFAULT_ROADMAP_FINDING_ISSUES_WEEKLY_ISSUE_LIMIT,
        ge=1,
        le=(CONST_ROADMAP_LIMIT_CEILING_FACTOR * DEFAULT_ROADMAP_FINDING_ISSUES_WEEKLY_ISSUE_LIMIT),
    )
    findings_limit: Annotated[int, Variable()] = Field(
        description=(
            "The most findings written into one finding issue body. The settings load refuses "
            "a value above 4 times the default"
        ),
        default=DEFAULT_ROADMAP_FINDING_ISSUES_FINDINGS_LIMIT,
        ge=1,
        le=CONST_ROADMAP_LIMIT_CEILING_FACTOR * DEFAULT_ROADMAP_FINDING_ISSUES_FINDINGS_LIMIT,
    )


class RoadmapGradeCheckConfig(BaseModel):
    """What the daily step `grade-check` does (#5173)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    mode: Annotated[RowMode, Variable()] = Field(
        description=(
            "Mode of `devops roadmap step grade-check` (`off`, `plan`, or `on`). "
            "`off` sends no request; `plan` evaluates held grades and logs would-be writes; "
            "`on` files, edits, and closes workflow grade issues when `--confirm` is passed"
        ),
        default=DEFAULT_ROADMAP_GRADE_CHECK_MODE,
    )


class RoadmapReleaseCheckConfig(BaseModel):
    """What the step `release-check` does (#12179)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    mode: Annotated[RowMode, Variable()] = Field(
        description=(
            "Mode of `devops roadmap step release-check` (`off`, `plan`, or `on`). "
            "`off` sends no request; `plan` checks the release that went live and logs the result; "
            "`on` adds one line to a GitHub release that passes and opens an issue for one that "
            "does not when `--confirm` is passed. `on` needs `max_error_lines`"
        ),
        default=DEFAULT_ROADMAP_RELEASE_CHECK_MODE,
    )
    max_error_lines: Annotated[int | None, Variable()] = Field(
        description=(
            "The most log lines of level error or higher that namespace `devops` may write in the "
            "30 minutes after a release goes live. Unset, the check gives the count and does not "
            "judge it, so no release passes. Set it from a week of measured values"
        ),
        default=None,
        ge=0,
    )


class RoadmapPremiseConfig(BaseModel):
    """What the triage step `premise` does (#5508)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    mode: Annotated[RowMode, Variable()] = Field(
        description=(
            "Mode of `devops roadmap step premise` (`off`, `plan`, or `on`). "
            "`off` runs nothing; `plan` records premise recommendations without `premise_reject`; "
            "`on` records `premise_reject` for each refused item"
        ),
        default=DEFAULT_ROADMAP_PREMISE_MODE,
    )


class RoadmapStallConfig(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    hours: Annotated[int, Variable()] = Field(
        description="The hours an item may stay in a phase before the stall alert fires",
        default=DEFAULT_ROADMAP_STALL_HOURS,
        gt=0,
    )


class RoadmapStateConfig(BaseModel):
    """The Valkey `valkey-roadmap`, which holds the shared state of the roadmap jobs (ADR
    0047).

    `url` is checked when a client reads `endpoint`, not when the settings load. The password of
    `username` is the credential `roadmap.state.password`.
    """

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    url: Annotated[str | None, Variable()] = Field(
        default=None,
        description=(
            "The Valkey endpoint of the shared state of the roadmap jobs, such as "
            "`valkey://valkey-roadmap.devops.svc.cluster.local:6379/0`, in the form of "
            "`valkey.url`. With no value, a process has no shared roadmap state, and each read of "
            "it is a miss. The URL holds no password: `roadmap.state.password` is in the OS "
            "keyring"
        ),
    )
    username: Annotated[str | None, Variable(segment="user")] = Field(
        default=None,
        description=(
            "The ACL user that a client of the roadmap state Valkey sends, such as `brain` or "
            "`agent`. The default user of that Valkey is off, so a client with no user reads "
            "nothing"
        ),
    )

    @property
    def endpoint(self) -> ValkeyEndpoint | None:
        """The endpoint of `url`, or None when `url` is unset or empty.

        A URL that is not valid raises `ConfigurationError` naming `roadmap.state.url`.
        """
        if not self.url:
            return None
        return parse_valkey_url(
            self.url,
            setting="roadmap.state.url",
            written_by="`devops config set roadmap.state.url`",
        )


class TrialMode(StrEnum):
    """Execution mode for a roadmap model trial (#5177)."""

    SHADOW = "shadow"
    SHARE = "share"


class ModelTrialConfig(BaseModel):
    """Configuration for a model tier trial on a roadmap task (#5177)."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True, hide_input_in_errors=True)

    task: str = Field(min_length=1, description="Task name under `ai.tasks` or `decision_model`")
    candidate: str = Field(min_length=1, description="Candidate gateway model or route")
    mode: TrialMode = Field(description="`shadow` (record beside current) or `share` (route share)")
    share: float = Field(
        default=0.2,
        ge=0.0,
        le=1.0,
        description="Share of items routed to `candidate` when `mode` is `share`",
    )
    name: str | None = Field(
        default=None,
        description="Optional explicit trial identifier logged as `trial=<name>`",
    )

    @property
    def trial_name(self) -> str:
        """Normalized identifier recorded on attempt result lines and trial records."""
        raw = self.name.strip() if self.name else f"{self.task}-{self.candidate}"
        cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "-", raw).strip("-")
        return cleaned[:64] if cleaned else self.task


class RoadmapErrorBudgetConfig(BaseModel):
    """SRE8 error-budget hold policy settings for the roadmap implement row (#7805, ADR 0048)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    mode: Annotated[RowMode, Variable()] = Field(
        description=(
            "Mode of the SRE8 error-budget hold in the implement row (`off`, `plan`, or `on`); "
            "starts in `plan` (#7805)"
        ),
        default=DEFAULT_ROADMAP_ERROR_BUDGET_MODE,
    )


class RoadmapConfig(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    alternatives: AlternativesConfig = Field(default_factory=AlternativesConfig)
    brain: RoadmapBrainConfig = Field(default_factory=RoadmapBrainConfig)
    error_budget: RoadmapErrorBudgetConfig = Field(default_factory=RoadmapErrorBudgetConfig)
    stage: RoadmapStageConfig = Field(default_factory=RoadmapStageConfig)
    implement: RoadmapImplementConfig = Field(default_factory=RoadmapImplementConfig)
    inbox: RoadmapInboxConfig = Field(default_factory=RoadmapInboxConfig)
    incident: RoadmapIncidentConfig = Field(default_factory=RoadmapIncidentConfig)
    intake: RoadmapIntakeConfig = Field(default_factory=RoadmapIntakeConfig)
    fix_conflict: RoadmapFixConflictConfig = Field(default_factory=RoadmapFixConflictConfig)
    fix_checks: RoadmapFixChecksConfig = Field(default_factory=RoadmapFixChecksConfig)
    renovate_repair: RoadmapRenovateRepairConfig = Field(
        default_factory=RoadmapRenovateRepairConfig
    )
    open: RoadmapOpenConfig = Field(default_factory=RoadmapOpenConfig)
    pages_health: RoadmapPagesHealthConfig = Field(default_factory=RoadmapPagesHealthConfig)
    docs_audit: RoadmapDocsAuditConfig = Field(default_factory=RoadmapDocsAuditConfig)
    usage_errors: RoadmapUsageErrorsConfig = Field(default_factory=RoadmapUsageErrorsConfig)
    task: RoadmapTaskConfig = Field(default_factory=RoadmapTaskConfig)
    finding_issues: RoadmapFindingIssuesConfig = Field(default_factory=RoadmapFindingIssuesConfig)
    grade_check: RoadmapGradeCheckConfig = Field(default_factory=RoadmapGradeCheckConfig)
    premise: RoadmapPremiseConfig = Field(default_factory=RoadmapPremiseConfig)
    release_check: RoadmapReleaseCheckConfig = Field(default_factory=RoadmapReleaseCheckConfig)
    review: RoadmapReviewConfig = Field(default_factory=RoadmapReviewConfig)
    project_review: RoadmapProjectReviewConfig = Field(default_factory=RoadmapProjectReviewConfig)
    refine: RoadmapRefineConfig = Field(default_factory=RoadmapRefineConfig)
    research: RoadmapResearchConfig = Field(default_factory=RoadmapResearchConfig)
    resolve: RoadmapResolveConfig = Field(default_factory=RoadmapResolveConfig)
    split: RoadmapSplitConfig = Field(default_factory=RoadmapSplitConfig)
    model_jobs: Annotated[int, Variable()] = Field(
        description="The most model Jobs that run at once in the cluster, for every repository together: the implement, stage and fix-checks Jobs (#5027, ADR 0049). A fix-checks Job that finds no free place is created suspended, and the implement and stage rows leave its place free, so a fix Job goes before a new implement or stage Job. `roadmap.stage.jobs` and the one implement Job of each repository still hold inside this limit",
        default=DEFAULT_ROADMAP_MODEL_JOBS,
        ge=1,
    )
    mcp: RoadmapMcpConfig = Field(default_factory=RoadmapMcpConfig)
    skip_authors: Annotated[list[str], Variable()] = Field(
        description="The logins of the bots whose issues no roadmap row takes, such as `dan-petty-renovate[bot]`, the bot of the Renovate App: its Dependency Dashboard is a tracking issue that Renovate writes again each run, no work item (#6038). Such an issue is no Item and no Candidate. A login matches only when it is equal, and an empty list skips no author",
        default_factory=lambda: list(DEFAULT_ROADMAP_SKIP_AUTHORS),
    )
    stall: RoadmapStallConfig = Field(default_factory=RoadmapStallConfig)
    state: RoadmapStateConfig = Field(default_factory=RoadmapStateConfig)
    verdict_partial_score: Annotated[float, Variable()] = Field(
        default=DEFAULT_ROADMAP_VERDICT_PARTIAL_SCORE,
        ge=0.0,
        le=1.0,
        description="The score of the verdict needs fix in the verdict score of stage and implement that `devops roadmap eval grades` gives. Mergeable scores 1, and a discard of the work of the job scores 0",
    )
    decisions: Annotated[dict[str, DecisionMode], Variable()] = Field(
        default_factory=lambda: dict(DEFAULT_ROADMAP_DECISIONS),
        description='The mode of each decision point of the roadmap jobs (ADR 0044, #4847), by the name of the point, as a JSON object such as `{"alternatives.adr_conflict_asked": "shadow"}`. `off` runs nothing. `rule` runs the deterministic rule and guards without a cuts file and records any configured model answers without acting. `shadow` runs the resolver chain (guards, proven rule, then the model of `ai.decision_model`, then the current behavior), records its band and the real result, and changes nothing. `on` lets the band act once fitted cuts pass the fit bar. A point that is not in the mapping is off. With no value set, the 3 soft caps `implement.repair_rounds`, `fix_conflict.soft_cap_rounds` and `refine.max_tries` run in `rule` (#9116), `alternatives.adr_conflict_asked` runs in `shadow` (#10605), and a value that you set replaces this whole mapping. A key that names no registered point stops the settings from loading. A point in `shadow` or in `on` needs a cuts file in the repository for its fitted cuts, and the load stops when the file is absent',
    )
    model_trials: Annotated[list[ModelTrialConfig], Variable()] = Field(
        default_factory=list,
        description=(
            "Model-tier trials for roadmap workflows (#5177). Each entry names `task`, "
            "`candidate` and `mode` (`shadow` or `share`); `share` (default 0.2) and `name` are "
            "optional. Defaults to empty (no active trial)"
        ),
    )

    @model_validator(mode="after")
    def _stage_job_timeouts_nest(self) -> RoadmapConfig:
        """tool < step < Job deadline (#5483): a call of an MCP tool ends before the time budget of
        a stage Job, and the field bound keeps the budget and the margin inside the deadline."""
        if self.stage.time_budget_seconds <= self.mcp.timeout_seconds:
            raise ValueError(
                "roadmap.stage.time_budget_seconds must be above roadmap.mcp.timeout_seconds"
            )
        return self

    @field_validator("model_trials", mode="before")
    @classmethod
    def _parse_model_trials(cls, value: Any) -> Any:
        """Parse `roadmap.model_trials` from a JSON list when passed through an env variable."""
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return []
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(f"roadmap.model_trials must be a JSON list: {exc.msg}") from exc
            if not isinstance(parsed, list):
                raise ValueError("roadmap.model_trials must be a JSON list of trial objects")
            return parsed
        return value

    @field_validator("decisions", mode="before")
    @classmethod
    def _parse_decisions(cls, value: Any) -> Any:
        """Read the modes from a JSON object, as a variable and `devops config set` give them."""
        return _json_mapping(value, "roadmap.decisions", "point name to mode")

    @field_validator("decisions")
    @classmethod
    def _check_decisions(cls, value: dict[str, DecisionMode]) -> dict[str, DecisionMode]:
        """Refuse a key that names no registered decision point, and `on` for a point with no
        fitted cuts. The light table of the points loads only when a key is set, and it imports no
        point module and no pydantic_ai (#4501)."""
        if value:
            from devops_cli.roadmap.decision_table import check_modes

            check_modes(value)
        return value


class DataConfig(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    dir: Annotated[Path, Variable()] = Field(
        description="Root data directory for local reviews, cache, logs, and artifacts (default: ./.data, ignored with .data/.gitignore when relative; outside devops-cli's own repository, ~/.local/share/devops-cli/.data for review data and for a command under `devops review`, `devops ai review` or `devops roadmap review`)",
        default_factory=lambda: DEFAULT_DATA_DIR,
    )
    analysis_dir: Annotated[Path, Variable()] = Field(
        description="Storage directory for pre-analysis metadata JSON files",
        default_factory=lambda: DEFAULT_ANALYSIS_DATA_DIR,
    )
    reviews_dir: Annotated[Path, Variable()] = Field(
        description="Storage directory for review session finding reports and artifacts",
        default_factory=lambda: DEFAULT_REVIEWS_DATA_DIR,
    )
    models_dir: Annotated[Path, Variable()] = Field(
        description="Storage directory for local model checkpoints and weights",
        default_factory=lambda: DEFAULT_MODELS_DATA_DIR,
    )
    cache_dir: Annotated[Path, Variable()] = Field(
        description="Storage directory for local response and retrieval cache",
        default_factory=lambda: DEFAULT_CACHE_DATA_DIR,
    )
    benchmarks_dir: Annotated[Path, Variable()] = Field(
        description="Storage directory for benchmark test runs and embedding leaderboard reports",
        default_factory=lambda: DEFAULT_BENCHMARKS_DATA_DIR,
    )
    rag_dir: Annotated[Path, Variable()] = Field(
        description="Storage directory for local vector embedding index cache and retrieval data",
        default_factory=lambda: DEFAULT_RAG_DATA_DIR,
    )
    samples_dir: Annotated[Path, Variable()] = Field(
        description="Storage directory for open-source sample repositories fetched at their pinned commits",
        default_factory=lambda: DEFAULT_SAMPLES_DATA_DIR,
    )
    runs_dir: Annotated[Path, Variable()] = Field(
        description="Storage directory for benchmark and evaluation run records, the run store's source of truth",
        default_factory=lambda: DEFAULT_RUNS_DATA_DIR,
    )
    tls_dir: Annotated[Path, Variable()] = Field(
        description="Storage directory for generated local CA and TLS certificates",
        default_factory=lambda: DEFAULT_TLS_DATA_DIR,
    )
    audit_log_path: Annotated[Path, Variable()] = Field(
        description="Path to structured audit JSONL log file",
        default_factory=lambda: DEFAULT_AUDIT_LOG_PATH,
    )
    feedback_dataset_path: Annotated[Path, Variable()] = Field(
        description="Path to feedback fine-tuning dataset JSONL file",
        default_factory=lambda: DEFAULT_FEEDBACK_DATASET_PATH,
    )

    @model_validator(mode="after")
    def _rebase_child_paths_if_custom_dir(self) -> DataConfig:
        if self.dir != DEFAULT_DATA_DIR:
            for field_name, default_val, rel_path in _DEFAULT_CHILD_DATA_PATHS:
                if getattr(self, field_name) == default_val:
                    setattr(self, field_name, self.dir / rel_path)
        return self


class FirecrawlConfig(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    api_key: str | None = None


class EgressConfig(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    proxy_url: Annotated[HttpUrlStr | None, Variable()] = Field(
        default=None,
        description="Address of an HTTP proxy that takes `CONNECT`, such as "
        "`http://agent-egress.devops.svc.cluster.local:3128` in the cluster. With it, each client "
        "that dials public addresses only, such as the GitHub client, dials the proxy, and the "
        "proxy looks up the host. The clients ignore `HTTPS_PROXY`. It has no default, and the "
        "clients dial the host without it",
    )


class BrowserConfig(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    url: Annotated[WsUrlStr | None, Variable()] = Field(
        default=None,
        description="WebSocket address of the Playwright browser server that loads a web page "
        "for its text, such as `ws://browser.research.svc.cluster.local:3000/` in the cluster. "
        "The server has no login, so the network controls who connects. It has no default",
    )


class SearchConfig(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    providers: Annotated[list[SearchProviderName], Variable()] = Field(
        description="The providers of web search, in the order that a search asks them: `searxng`, `duckduckgo` or `firecrawl`. A provider that is not configured is skipped: `searxng` without `search.searxng_url`, and `firecrawl` without its key. A search goes to the next provider when one fails or returns no hit, and the first provider with a hit answers",
        default_factory=lambda: list(DEFAULT_SEARCH_PROVIDERS),
    )
    language: Annotated[str, Variable()] = Field(
        description="The language of a web search, as the `Accept-Language` of its request",
        default=DEFAULT_SEARCH_LANGUAGE,
        min_length=2,
    )
    searxng_url: Annotated[HttpUrlStr | None, Variable()] = Field(
        default=None,
        description="Address of the SearXNG service for web search, such as "
        "`http://searxng.research.svc.cluster.local:8080` in the cluster, or `http://127.0.0.1:8080` "
        "on a workstation after `kubectl port-forward -n research svc/searxng 8080:8080`. A cluster "
        "address needs `ai.allow_private_network`. It has no default, and `searxng` is skipped "
        "without it",
    )


class InfraRepoConfig(BaseModel):
    """One infra repo of `infra.repos`: a git repository with an Ansible inventory, its playbooks
    and roles, which `devops infra` manages (#5120). The entry holds operational keys only. The
    facts of the repository, such as its inventory and its playbook folder, are in its project
    profile (`.devops/project.toml`, its type template and detection)."""

    model_config = ConfigDict(
        extra="forbid", frozen=False, validate_assignment=True, hide_input_in_errors=True
    )

    repo: str = Field(description="The GitHub repository of the infra repo, as owner/name")
    path: Path | None = Field(
        default=None,
        description="The local checkout of the repository. Unset, it is `<repos.base_dir>/<owner>/<name>`",
    )
    kube_context: str | None = Field(
        default=None,
        description="The context of the local kubeconfig for the cluster whose nodes are hosts of the repository",
    )
    ssh_key_prefix: str = Field(
        default=DEFAULT_INFRA_SSH_KEY_PREFIX,
        min_length=1,
        description="The `devops ssh` prefix of the local private key that Ansible connects with",
    )
    agent_access: AgentAccess = Field(
        default=AgentAccess.NONE,
        description="What an agent may do on the hosts of the repository. `none`: read local files and settings, and run a dry run. `plan`: also check host state and plan, which reach the hosts. `safe`: also apply a plan with no disruptive task and no task that check mode skipped, and uncordon a node. `full`: also apply any plan, and drain, restart or reboot one node at a time. A person may do everything. Only a person sets a level above `none`",
    )

    @field_validator("repo")
    @classmethod
    def _repo_is_owner_and_name(cls, value: str) -> str:
        """The entry names one GitHub repository as `owner/name` (`RepoRef`)."""
        try:
            RepoRef(value)
        except DevOpsValidationError as exc:
            raise DevOpsValidationError(
                ERRORS.config.infra_repo_invalid.format(value=value[:80]),
                field="infra.repos",
            ) from exc
        return value


class InfraConfig(BaseModel):
    """`devops infra`: the infra repos, and the bounds of a plan, a drain and a node restart."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    plan_max_age_hours: Annotated[int, Variable()] = Field(
        default=DEFAULT_INFRA_PLAN_MAX_AGE_HOURS,
        gt=0,
        description="The age in hours after which a plan of an infra repo is too old to apply",
    )
    drain_timeout_seconds: Annotated[int, Variable()] = Field(
        default=DEFAULT_INFRA_DRAIN_TIMEOUT_SECONDS,
        gt=0,
        description="The time in seconds that the drain of one node may take. A pod on the node with a longer grace period makes the bound its grace period and 60 s more",
    )
    node_ready_timeout_seconds: Annotated[int, Variable()] = Field(
        default=DEFAULT_INFRA_NODE_READY_TIMEOUT_SECONDS,
        gt=0,
        description="The longest time in seconds that `devops infra` waits for a node to be Ready again",
    )
    repos: list[InfraRepoConfig] = Field(
        default_factory=list,
        description="The infra repos, each with operational keys only: `repo` (owner/name), `path`, `kube_context`, `ssh_key_prefix` and `agent_access` (`none`, `plan`, `safe` or `full`; `none` when absent). The facts of a repository are in its project profile, `.devops/project.toml`. `devops infra onboard` writes an entry",
    )

    @field_validator("repos")
    @classmethod
    def _repos_are_distinct(cls, values: list[InfraRepoConfig]) -> list[InfraRepoConfig]:
        """No two entries name one repository, also in two spellings."""
        seen: dict[RepoRef, str] = {}
        for entry in values:
            repo = RepoRef(entry.repo)
            if repo in seen:
                raise DevOpsValidationError(
                    ERRORS.config.infra_repo_repeated.format(
                        key=repo.key, first=seen[repo], second=entry.repo
                    ),
                    field="infra.repos",
                )
            seen[repo] = entry.repo
        return values

    def entry(self, repo: RepoRef) -> InfraRepoConfig | None:
        """The entry of `repo`, or None."""
        return next((entry for entry in self.repos if RepoRef(entry.repo) == repo), None)


class ResearchJudgeConfig(BaseModel):
    """Configuration for the research judge agent (#3909)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    record_limit: Annotated[int, Variable()] = Field(
        default=DEFAULT_RESEARCH_JUDGE_RECORD_LIMIT,
        description="Maximum number of records to evaluate during a single research sweep",
        ge=1,
    )
    daily_token_limit: Annotated[int, Variable()] = Field(
        default=DEFAULT_RESEARCH_JUDGE_DAILY_TOKEN_LIMIT,
        description="Daily token limit for research judge evaluations",
        ge=1,
    )


class ResearchConfig(BaseModel):
    """Configuration for research sweep and evaluations (#3909)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    judge: ResearchJudgeConfig = ResearchJudgeConfig()
    max_requests_per_sweep: Annotated[int, Variable()] = Field(
        default=DEFAULT_RESEARCH_MAX_REQUESTS_PER_SWEEP,
        description="Maximum HTTP requests to endoflife.date per research sweep",
        ge=1,
    )
    max_candidates_per_sweep: Annotated[int, Variable()] = Field(
        default=DEFAULT_RESEARCH_MAX_CANDIDATES_PER_SWEEP,
        description="Maximum actionable findings filed as intake candidates per research sweep",
        ge=1,
    )


class StoreConfig(BaseModel):
    """S3-compatible content store configuration (#4761)."""

    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    s3_endpoint: Annotated[HttpUrlStr | None, Variable()] = Field(
        default=None,
        description="S3-compatible gateway endpoint URL for the content store",
    )
    web_base_url: Annotated[HttpUrlStr | None, Variable()] = Field(
        default=None,
        description="Public web base URL serving web-visible store prefixes",
    )
    region: Annotated[str, Variable()] = Field(
        default=DEFAULT_STORE_REGION,
        min_length=1,
        description=f"AWS SigV4 region for content store signing (default: {DEFAULT_STORE_REGION})",
    )
    request_timeout_seconds: Annotated[float, Variable()] = Field(
        default=DEFAULT_STORE_REQUEST_TIMEOUT_SECONDS,
        gt=0,
        description=(
            "Connect and read timeout in seconds for content store requests (#4733). "
            "Keeps store operations within the surrounding job deadline."
        ),
    )

    @field_validator("s3_endpoint", "web_base_url", mode="before")
    @classmethod
    def _blank_url_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class DevcontainerConfig(BaseModel):
    """Configuration of the dev container commands (#11581)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    backup_repository: Annotated[str | None, Variable()] = Field(
        default=None,
        description=(
            "restic repository for the backup of the agent state, such as "
            "`s3:https://s3.example.com/agent-state`. With no value, no backup runs"
        ),
    )


class ArtifactsConfig(BaseModel):
    """Where Service jobs publish artifacts: the `artifacts` content kind owns bucket and prefix (#10725)."""

    model_config = ConfigDict(frozen=False, validate_assignment=True, hide_input_in_errors=True)
    enabled: Annotated[bool, Variable()] = Field(
        default=False,
        description="Let Service jobs publish artifacts to the object store bucket `artifacts`, which has no anonymous read; read one with `devops store get artifacts <key>` and your own store credentials",
    )
    jobs: Annotated[list[str], Variable()] = Field(
        default_factory=list,
        description="Names of the Service jobs that may publish an artifact; an empty list allows no job",
    )
    max_bytes: Annotated[int, Variable()] = Field(
        default=DEFAULT_ARTIFACTS_MAX_BYTES,
        gt=0,
        description="Largest artifact in bytes that a job may publish; a larger artifact is refused",
    )


class TFStackConfig(BaseModel):
    """One entry in `tf.stacks` giving the agent access level of an OpenTofu stack (#5320)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    path: str = Field(
        min_length=1,
        description="Relative or trailing directory path of the OpenTofu stack, such as `tf/github/dan-petty`",
    )
    agent_access: TFAccessLevel | None = Field(
        default=None,
        description=(
            "What an agent may do on this stack: `plan` or `apply`. Defaults to `plan` for "
            "`tf/github` stacks and `None` (no restriction) for other stacks. A person may do "
            "everything"
        ),
    )
    repo: str | None = Field(
        default=None,
        description=(
            "Optional GitHub `owner/name` repository holding this OpenTofu stack for scheduled "
            "drift runs (#5328)"
        ),
    )

    @field_validator("repo", mode="before")
    @classmethod
    def _normalize_repo(cls, value: Any) -> str | None:
        """Strip blank repository strings to `None`."""
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value  # type: ignore[no-any-return]

    @field_validator("agent_access", mode="before")
    @classmethod
    def _validate_agent_access(cls, value: Any) -> TFAccessLevel | None:
        """Reject unknown agent access levels with a clear `plan` or `apply` message."""
        if value is None or isinstance(value, TFAccessLevel):
            return value
        if isinstance(value, str):
            try:
                return TFAccessLevel(value)
            except ValueError:
                pass
        raise ValueError(
            ERRORS.tf.agent_access_invalid.format(key=TF_AGENT_ACCESS_KEY, value=value)
        )

    @model_validator(mode="after")
    def _default_github_stack_agent_access(self) -> Self:
        """Default omitted `agent_access` under `tf/github` to `plan`."""
        if self.agent_access is None and is_github_stack_path(self.path):
            object.__setattr__(self, "agent_access", TFAccessLevel.PLAN)
        return self


class TFGitHubReaderConfig(BaseModel):
    """Read-only GitHub App that agent plans in `tf/github` mint an installation token from (#5320)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    app_id: Annotated[int | None, Variable()] = Field(
        default=None,
        gt=0,
        description="ID of the `devops-settings-reader` GitHub App used for agent `tf plan` runs in `tf/github`",
    )
    installation_id: Annotated[int | None, Variable()] = Field(
        default=None,
        gt=0,
        description="Installation ID of `devops-settings-reader` on the target owner for agent `tf plan` runs in `tf/github`",
    )


class TFConfig(BaseModel):
    """`devops tf`: OpenTofu stack access policies and GitHub reader App identity (#5320)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    stacks: list[TFStackConfig] = Field(
        default_factory=list,
        description="OpenTofu stacks and their agent access level (`plan` or `apply`)",
    )
    converge_roots: dict[str, str] | None = Field(
        default=None,
        description=(
            "Optional mapping of allowed `devops tf converge` relative root paths to "
            "`owner/repo` slugs; defaults to `CONST_TF_CONVERGE_ROOTS` when omitted"
        ),
    )
    converge_review_required_roots: list[str] | None = Field(
        default=None,
        description=(
            "Optional list of `devops tf converge` root paths requiring two-run saved-plan "
            "SHA-256 review; defaults to `CONST_TF_CONVERGE_REVIEW_REQUIRED_ROOTS` when omitted"
        ),
    )
    github_reader: TFGitHubReaderConfig = Field(default_factory=TFGitHubReaderConfig)

    @field_validator("stacks")
    @classmethod
    def _stacks_are_distinct(cls, values: list[TFStackConfig]) -> list[TFStackConfig]:
        """Reject duplicate stack paths even across `./` or trailing-slash spellings."""
        seen: dict[str, str] = {}
        for entry in values:
            norm = normalize_stack_path(entry.path)
            if norm in seen:
                raise ValueError(
                    f"Duplicate tf.stacks entry {entry.path!r} matches {seen[norm]!r}."
                )
            seen[norm] = entry.path
        return values


class OutputConfig(BaseModel):
    """Terminal output styling preferences."""

    model_config = ConfigDict(extra="ignore")

    syntax_theme: Literal["ansi_dark", "ansi_light"] = "ansi_dark"


class UIConfig(BaseModel):
    """Interactive Textual UI preferences."""

    model_config = ConfigDict(extra="ignore")

    theme: Literal["dark", "light"] = "dark"


class PrMergeConfig(BaseModel):
    """Policy settings for `devops pr merge` (#9564)."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    agent_repositories: list[str] = Field(
        default_factory=list,
        description=(
            "GitHub repositories (`owner/name`) where an agent caller may run `devops pr merge`. "
            "Empty by default so agent merges stay refused outside repositories the owner allows"
        ),
    )

    @field_validator("agent_repositories")
    @classmethod
    def _validate_agent_repositories(cls, value: list[str]) -> list[str]:
        return _check_repository_names(value, "pr.merge.agent_repositories")


class PrConfig(BaseModel):
    """Settings for `devops pr` commands."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True, hide_input_in_errors=True)

    merge: PrMergeConfig = Field(default_factory=PrMergeConfig)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        extra="ignore",
        frozen=False,
        hide_input_in_errors=True,
        validate_assignment=True,
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """`Settings(...)` holds its arguments and the defaults, and reads no variable and no file.
        `load_settings` builds the settings from the sources that `setting_sources` declares."""
        return (init_settings,)

    github: GitHubConfig = GitHubConfig()
    pr: PrConfig = Field(default_factory=PrConfig)
    ssh: SSHConfig = SSHConfig()
    repos: ReposConfig = ReposConfig()
    workspace: WorkspaceConfig = WorkspaceConfig()
    grafana: GrafanaConfig = GrafanaConfig()
    prometheus: PrometheusConfig = PrometheusConfig()
    argocd: ArgoCDConfig = ArgoCDConfig()
    renovate: RenovateConfig = RenovateConfig()
    gitea: GiteaConfig = GiteaConfig()
    mattermost: MattermostConfig = MattermostConfig()
    qdrant: QdrantConfig = QdrantConfig()
    valkey: ValkeyConfig = ValkeyConfig()
    loki: LokiConfig = LokiConfig()
    tempo: TempoConfig = TempoConfig()
    pyroscope: PyroscopeConfig = PyroscopeConfig()
    artifacts: ArtifactsConfig = ArtifactsConfig()
    telemetry: TelemetryConfig = TelemetryConfig()
    k8s: KubernetesConfig = KubernetesConfig()
    cloudflare: CloudflareConfig = CloudflareConfig()
    domain: str | None = Field(
        default=None,
        description="Default domain name for the environment or workstation",
    )
    sandbox: SandboxConfig = SandboxConfig()
    ai: AIConfig = AIConfig()
    open_webui: OpenWebUIConfig = OpenWebUIConfig()
    data: DataConfig = DataConfig()
    service: ServiceConfig = ServiceConfig()
    roadmap: RoadmapConfig = RoadmapConfig()
    research: ResearchConfig = ResearchConfig()
    firecrawl: FirecrawlConfig = FirecrawlConfig()
    egress: EgressConfig = EgressConfig()
    browser: BrowserConfig = BrowserConfig()
    search: SearchConfig = SearchConfig()
    infra: InfraConfig = InfraConfig()
    store: StoreConfig = StoreConfig()
    devcontainer: DevcontainerConfig = DevcontainerConfig()
    tf: TFConfig = TFConfig()
    output: OutputConfig = OutputConfig()
    ui: UIConfig = UIConfig()
    # The values that `load_settings` returned, so `save_settings` writes only the keys that
    # changed after the load (#1999). Settings made in code have none, and start from the defaults.
    _loaded: dict[str, Any] | None = PrivateAttr(default=None)


def _key_field(key: str) -> FieldInfo:
    """The settings field that the dotted `key` of a declared setting names."""
    model: type[BaseModel] = Settings
    *path, name = key.split(".")
    for part in path:
        model = typing.cast(type[BaseModel], model.model_fields[part].annotation)
    return model.model_fields[name]


def setting_default(key: str) -> Any:
    """The default that the settings field of the dotted `key` declares.

    A module outside `config/` reads a setting from the loaded settings. It reads this only where
    no settings are loaded, so a config file or a variable that sets the key is never ignored
    where the settings are at hand (#2447).
    """
    return _key_field(key).get_default(call_default_factory=True)


def _nested(values: dict[str, Any], key: str, value: Any) -> None:
    """Put `value` at the dotted `key` of the nested mapping `values`."""
    *path, name = key.split(".")
    for part in path:
        values = values.setdefault(part, {})
    values[name] = value


class SettingVariables(PydanticBaseSettingsSource):
    """The settings that their variables set (`config/env.py`), as a settings source.

    An empty variable sets nothing. A list setting takes a JSON list or comma-separated values.
    `DEVOPS_CLI_DATA_DIR` also sets each data path that no variable of its own sets, under that
    directory, so the data paths of a config file do not apply.
    """

    def __init__(self, settings_cls: type[BaseSettings], keys: Iterable[str] | None = None) -> None:
        super().__init__(settings_cls)
        variables = setting_variables()
        # The variable that gave each key, so a value that does not validate names its variable.
        self.variables_set: dict[str, str] = {}
        self._values: dict[str, Any] = {}
        for key in variables if keys is None else keys:
            value = os.environ.get(variables[key])
            if value:
                is_list = _is_list_annotation(_key_field(key).annotation)
                self._set(key, _coerce_setting_value(value, is_list), variables[key])
        data_dir = self._values.get("data", {}).get("dir")
        if data_dir:
            for field_name, _default, relative in _DEFAULT_CHILD_DATA_PATHS:
                if f"data.{field_name}" not in self.variables_set:
                    self._set(
                        f"data.{field_name}", Path(data_dir) / relative, variables["data.dir"]
                    )

    def _set(self, key: str, value: Any, variable: str) -> None:
        _nested(self._values, key, value)
        self.variables_set[key] = variable

    def get_field_value(self, field: FieldInfo, field_name: str) -> tuple[Any, str, bool]:
        return self._values.get(field_name), field_name, False

    def __call__(self) -> dict[str, Any]:
        return copy.deepcopy(self._values)


class MappingSource(PydanticBaseSettingsSource):
    """The settings that one mapping holds, as a settings source: a config file as one load read
    it, or a fixed layer."""

    def __init__(self, settings_cls: type[BaseSettings], values: dict[str, Any]) -> None:
        super().__init__(settings_cls)
        self._values = values

    def get_field_value(self, field: FieldInfo, field_name: str) -> tuple[Any, str, bool]:
        return self._values.get(field_name), field_name, False

    def __call__(self) -> dict[str, Any]:
        return self._values


_FileStamp = tuple[str, int, int]
_ConfigCacheEntry = tuple[tuple[_FileStamp, _FileStamp, _FileStamp], "ConfigLayers"]

_CONFIG_CACHE_LOCK = threading.Lock()
# Keyed on what selects the project/override files that are read -- DEVOPS_CLI_CONFIG,
# DEVOPS_CLI_CONFIG_OVERRIDE, the working directory the project lookup walks up from, and whether
# the rule for a command that reads a tree it does not own holds, which skips that lookup (#972).
# The global path is one for the whole process, so it is no part of the key. The rule's check of
# the working directory's repository is cached in `core.repo`, so the key costs no walk of the tree.
_CONFIG_CACHE: dict[tuple[str, str, str, bool], _ConfigCacheEntry] = {}


def _file_stamp(path: Path | None) -> _FileStamp:
    """Summarise a configuration file as its path, modification time and size.

    A file that is absent stamps as zeroes rather than being omitted, so that creating it
    later reads as a change instead of as the same "no file" it was before.
    """
    if path is None:
        return ("", 0, 0)
    try:
        stat = path.stat()
    except OSError:
        return (str(path), 0, 0)
    return (str(path), stat.st_mtime_ns, stat.st_size)


def _stamps_are_settled(stamps: tuple[_FileStamp, ...]) -> bool:
    """Report whether every stamped file has been still long enough to be trusted."""
    cutoff_ns = (time.time() - CONST_SETTINGS_CACHE_SETTLE_SECONDS) * 1_000_000_000
    return all(mtime_ns < cutoff_ns for _, mtime_ns, _ in stamps)


def _read_config_file(path: Path) -> Any:
    """The YAML 1.2 document of the config file `path`, or `{}` for an empty file.

    A settings save writes YAML 1.2, so the load reads the same version (#4481). A file that is not
    valid YAML raises ConfigurationError that names the file, the type of the error, and its line
    and column when the error has a mark, and quotes no text of the file (`load_yaml`, #1468). An
    `OSError` names only the file and is not a YAML problem, so it goes up as it is.
    """
    return load_yaml(
        lambda: parse_config_yaml(path.read_text(encoding="utf-8")) or {},
        name=str(path),
        action=ERRORS.config.not_yaml_load,
    )


def _resolve_env_config_path(env_name: str) -> Path | None:
    """Validate and resolve a config file path from environment variable `env_name`."""
    raw = os.environ.get(env_name)
    if not raw:
        return None
    from devops_cli.core.paths import is_forbidden_system_path, validate_no_path_traversal
    from devops_cli.exceptions.security import SecurityError

    validate_no_path_traversal(raw, label=env_name)
    resolved = Path(raw).resolve()
    if is_forbidden_system_path(resolved):
        raise SecurityError(f"{env_name} cannot target forbidden system path: '{raw}'.")
    return resolved


def override_config_path() -> Path | None:
    """Optional override config file path from `DEVOPS_CLI_CONFIG_OVERRIDE`."""
    resolved = _resolve_env_config_path(CONFIG_OVERRIDE_ENV)
    if resolved is not None and resolved.is_dir():
        return None
    return resolved


def config_layer_paths() -> tuple[Path, Path | None]:
    """The config files that the settings read: the global config file, and the project config
    file or None when there is no project file. A value in the project file wins over the global
    file (`setting_sources`).

    `load_settings` reads these files, and `devops config audit-keys` scans them, so a file that
    gives a value to the settings is also a file that the audit scans (#2426). A file need not
    exist.
    """
    return CONFIG_PATH, _find_project_config_path()


@dataclass(frozen=True)
class ConfigLayers:
    """The config files of one load, each as its file holds it."""

    project_path: Path | None
    project: dict[str, Any]
    global_config: dict[str, Any]
    override_path: Path | None = None
    override: dict[str, Any] = field(default_factory=dict)

    def ordered_sources(self) -> tuple[tuple[Path | None, dict[str, Any]], ...]:
        """Config layers in precedence order (highest first)."""
        return (
            (self.override_path, self.override),
            (self.project_path, self.project),
            (CONFIG_PATH, self.global_config),
        )


def _read_config_mapping(path: Path | None) -> dict[str, Any]:
    """The mapping of the config file `path`; `{}` when it is absent or empty."""
    if path is None or not path.exists():
        return {}
    data = _read_config_file(path)
    if not isinstance(data, dict):
        raise ConfigurationError(ERRORS.config.not_mapping.format(path=path))
    return data


def _without_none(values: dict[str, Any]) -> dict[str, Any]:
    """`values` without the keys whose value is None, at any depth: a project file's null is no
    value, so the global file's value of the key stays."""
    return {
        key: _without_none(value) if isinstance(value, dict) else value
        for key, value in values.items()
        if value is not None
    }


def _config_layers() -> ConfigLayers:
    """Return the config files, re-reading them only when one of them changed.

    Settings are consulted from per-request paths, yet each call otherwise walked the
    directory tree hunting for a project config and re-parsed both YAML layers to arrive
    at the identical mapping. Reuse is conditional on the files that supplied the values
    still carrying the stamp they had when parsed, so an edit made by any process is
    honoured on the next call rather than a snapshot living for the process lifetime.
    Only the discovery walk is taken on trust: a project config file created after the
    first load is picked up once the cache is reset, because a stamp of a file that did
    not exist cannot report where a new one appeared.

    The caller receives a copy, since the settings built from these mappings are mutable and
    a caller editing one before saving must not rewrite what every later load sees.
    """
    cache_key = (
        os.environ.get(PROJECT_CONFIG_ENV, ""),
        os.environ.get(CONFIG_OVERRIDE_ENV, ""),
        os.getcwd(),
        reads_untrusted_trees(),
    )
    with _CONFIG_CACHE_LOCK:
        entry = _CONFIG_CACHE.get(cache_key)
    if entry is not None:
        cached_stamps, cached_layers = entry
        if cached_stamps == (
            _file_stamp(CONFIG_PATH),
            _file_stamp(cached_layers.project_path),
            _file_stamp(cached_layers.override_path),
        ):
            return copy.deepcopy(cached_layers)

    # Stamped before the read, so a write that races the read leaves a stamp that looks
    # older than the content held -- which costs a re-read, never a stale answer.
    global_path, project_path = config_layer_paths()
    override_path = override_config_path()
    stamps = (_file_stamp(global_path), _file_stamp(project_path), _file_stamp(override_path))
    layers = ConfigLayers(
        project_path,
        _without_none(_read_config_mapping(project_path)),
        _read_config_mapping(global_path),
        override_path,
        _without_none(_read_config_mapping(override_path)),
    )
    if _stamps_are_settled(stamps):
        with _CONFIG_CACHE_LOCK:
            # A different key means a different working directory or configuration path,
            # which strands the previous entry; keeping it would grow without bound.
            _CONFIG_CACHE.clear()
            _CONFIG_CACHE[cache_key] = (stamps, copy.deepcopy(layers))
    return layers


def _row_mode_keys(model: type[BaseModel], prefix: str = "") -> Iterator[str]:
    """Yield dotted setting keys of every `RowMode` field reachable from `model` (#9684)."""
    row_mode_args = typing.get_args(RowMode)
    for name, field_info in model.model_fields.items():
        dotted = f"{prefix}.{name}" if prefix else name
        annotation = field_info.annotation
        if (
            typing.get_origin(annotation) is Literal
            and typing.get_args(annotation) == row_mode_args
        ):
            yield dotted
        elif isinstance(annotation, type) and issubclass(annotation, BaseModel):
            yield from _row_mode_keys(annotation, dotted)


def _refuse_row_mode_in_override(layers: ConfigLayers) -> None:
    """Refuse any `RowMode` setting declared in `DEVOPS_CLI_CONFIG_OVERRIDE` (ADR 0048, #9684)."""
    if not layers.override:
        return
    for key in _row_mode_keys(Settings):
        if _holds(layers.override, tuple(key.split("."))):
            raise ConfigurationError(
                ERRORS.config.override_row_mode.format(path=layers.override_path, key=key),
                key=key,
            )


def setting_sources(layers: ConfigLayers) -> tuple[PydanticBaseSettingsSource, ...]:
    """The order in which every setting resolves, the first source that holds it winning: its
    variable, the override file, the project config file, then the global config file. A setting
    that no source holds keeps the default of its field. A credential resolves in its own chain,
    which `security.secrets.build_default_resolver` declares: the keyring, Vault, its variable,
    then the config file."""
    _refuse_row_mode_in_override(layers)
    return (
        SettingVariables(Settings),
        MappingSource(Settings, layers.override),
        MappingSource(Settings, layers.project),
        MappingSource(Settings, layers.global_config),
    )


def _declared_prefix(location: tuple[str, ...], layers: ConfigLayers) -> tuple[int, str] | None:
    """The override, project or global layer that holds the longest prefix of `location` as a key,
    with the length of that prefix, or None when no config file holds one (#4610)."""
    for size in range(len(location), 0, -1):
        prefix = location[:size]
        if any(_holds(mapping, prefix) for _, mapping in layers.ordered_sources()):
            return size, ".".join(prefix)
    return None


def _holds(mapping: dict[str, Any], path: tuple[str, ...]) -> bool:
    """Whether `mapping` holds the nested key `path`."""
    node: Any = mapping
    for part in path:
        if not isinstance(node, dict) or part not in node:
            return False
        node = node[part]
    return True


def _config_file_error(exc: ValidationError, layers: ConfigLayers) -> ConfigurationError | None:
    """The error of the first refused value that a config file holds, with the file, the setting
    and the reason, or None when no config file holds the key of the error (#4610)."""
    for error in exc.errors(include_url=False, include_input=False):
        location = tuple(str(part) for part in error["loc"])
        found = _declared_prefix(location, layers)
        if found is None:
            continue
        _, key = found
        key_parts = tuple(key.split("."))
        path = next(
            (
                layer_path
                for layer_path, mapping in layers.ordered_sources()
                if layer_path is not None and _holds(mapping, key_parts)
            ),
            CONFIG_PATH,
        )
        reason = error["msg"].removeprefix("Value error, ")
        text = ERRORS.config.file_value_error.format(
            path=path, key=key, location=".".join(location), reason=reason
        )
        return ConfigurationError(text, key=key)
    return None


def _variable_error(
    exc: ValidationError, sources: Iterable[PydanticBaseSettingsSource]
) -> ConfigurationError | None:
    """The error of the first value that does not validate and that a variable gave, if one did."""
    variables = next((s.variables_set for s in sources if isinstance(s, SettingVariables)), {})
    for error in exc.errors(include_url=False, include_input=False):
        location = ".".join(str(part) for part in error["loc"])
        key = next((k for k in variables if location == k or location.startswith(f"{k}.")), None)
        if key is not None:
            reason = error["msg"].removeprefix("Value error, ")
            return ConfigurationError(
                f"Environment variable {variables[key]} cannot set {key}: {location}: {reason}",
                key=key,
            )
    return None


def _settings_from(sources: tuple[PydanticBaseSettingsSource, ...]) -> Settings:
    """The settings that `sources` give, the first source that holds a key winning."""
    try:
        return Settings(_build_sources=(sources, {}))
    except ValidationError as exc:
        refused = _variable_error(exc, sources)
        if refused is None:
            raise
        raise refused from exc


def reset_settings_cache() -> None:
    """Discard parsed configuration so the next load reads the files from disk again."""
    with _CONFIG_CACHE_LOCK:
        _CONFIG_CACHE.clear()


def load_settings() -> Settings:
    """Load the settings from the sources that `setting_sources` declares.

    While a command that reads a tree it does not own runs, such as a review, from a repository
    other than devops-cli's own, the project layer is only the file `DEVOPS_CLI_CONFIG` names
    (`_find_project_config_path`, #972). The variables stay outside the cache of the files: they
    cost microseconds to read, and a variable exported after the first load must still take effect.
    """
    layers = _config_layers()
    try:
        settings = _settings_from(setting_sources(layers))
    except ValidationError as exc:
        # A key that a section refuses gets its file, its line and the command that removes it,
        # which the error of pydantic does not give (#2201).
        from devops_cli.config import unknown_keys

        refused = unknown_keys.refused_keys(exc)
        if refused:
            raise unknown_keys.unknown_keys_error(
                refused,
                (layers.override_path, layers.project_path, CONFIG_PATH),
                active=layers.project_path or CONFIG_PATH,
            ) from exc
        # A value that a validator refuses becomes one line with the file and the setting, as a
        # refused variable does (#4610). A validation error from no config-file key stays as it
        # is: a model-level error can come from a variable.
        if (file_error := _config_file_error(exc, layers)) is not None:
            raise file_error from exc
        raise
    settings._loaded = settings.model_dump(mode="json")
    return settings


def telemetry_from_environment() -> TelemetryConfig:
    """The telemetry section from its registered variables alone, for settings that cannot load.

    An unreadable configuration layer, or a registered variable that cannot apply, may be the one
    turning export off, so export stays off unless `DEVOPS_CLI_TELEMETRY_ENABLED` turns it on: an
    opt-out never fails open to the default (#956).
    """
    sources = (
        SettingVariables(Settings, _TELEMETRY_ENV_OPTIONS),
        MappingSource(Settings, {"telemetry": {"enabled": False}}),
    )
    try:
        return _settings_from(sources).telemetry
    except ConfigurationError, ValidationError:
        return TelemetryConfig(enabled=False)


def _match_dir_candidate(d: Path, candidate_names: tuple[str, ...]) -> Path | None:
    """Find the first non-forbidden regular config file candidate in directory d."""
    from devops_cli.core.paths import is_forbidden_system_path

    for name in candidate_names:
        p = d / name
        if p.is_file() and not p.is_symlink():
            resolved = p.resolve()
            if not is_forbidden_system_path(resolved):
                return resolved
    return None


def project_config_directories(start_dir: Path) -> Iterator[Path]:
    """The directories whose project config file counts, nearest first.

    `start_dir` always counts. An ancestor counts only when it is a project root, which holds
    `.git` or `.devcontainer`, and the first project root ends the walk. A `config.yaml` in a
    shared directory, such as the system temporary directory, is so no project config (#3585).
    """
    for d in (start_dir, *start_dir.parents):
        is_project_root = (d / ".git").exists() or (d / ".devcontainer").exists()
        if d == start_dir or is_project_root:
            yield d
        if is_project_root:
            return


def _find_project_config_path(base_dir: Path | None = None) -> Path | None:
    """Locate candidate project/devcontainer config file from env, base_dir, or ancestor directories.

    While a command that reads a tree it does not own runs, such as a review, only the file
    `DEVOPS_CLI_CONFIG` names counts (#972). The walk would find a config the tree under review
    commits, which could name the gateway its model traffic and API key go to; a project config
    is a feature for the user's own repositories, and naming one is the explicit opt-in. The walk
    still runs in devops-cli's own repository, whose code already runs in this process
    (`reads_untrusted_trees`, `core.repo.is_own_source_repository`).

    The walk goes up from the base directory. It takes a config file in the base directory, and in
    an ancestor only when that ancestor is a project root: it holds `.git` or `.devcontainer`. The
    walk ends at the first project root. So a stray `config.yaml` in a shared directory, such as
    the system temporary directory, is no project config (#3585).
    """
    env_config = os.environ.get(PROJECT_CONFIG_ENV)
    if env_config:
        env_p = Path(env_config).resolve()
        if not env_p.is_dir():
            return env_p
    if reads_untrusted_trees():
        return None

    for d in project_config_directories((base_dir or Path.cwd()).resolve()):
        candidate = _match_dir_candidate(d, PROJECT_CONFIG_CANDIDATES)
        if candidate is not None:
            return candidate
    return None


def get_active_config_path(base_dir: Path | None = None) -> Path:
    """Return active config file path (DEVOPS_CLI_CONFIG > project config > ~/.config)."""
    resolved = _resolve_env_config_path(PROJECT_CONFIG_ENV)
    if resolved is not None:
        return resolved
    found = _find_project_config_path(base_dir=base_dir)
    return found if found is not None else CONFIG_PATH


def save_settings(
    settings: Settings, target_path: Path | None = None, *, keys: Iterable[str] = ()
) -> None:
    """Write the settings that changed after `load_settings` returned them into a config file.

    Secrets stay in the keyring only. The write edits the file in place (`round_trip`, #1999): it
    writes only the keys whose values changed, and it keeps the comments, the order of the keys and
    the keys that the model does not know. A value that a default, another config file or an
    environment variable gives, and that did not change, stays out of the file. Settings made in
    code, not by `load_settings`, count each value that differs from the default as a change.
    `keys` names dotted keys to write also when they hold the value that they had after the load,
    such as the key that a person names to `devops config set`.

    A write that changes the file first copies the file beside itself, and then records the
    command and the changed keys in the audit log (`write_history`, #1921). A write that leaves
    every byte of the file as it is writes nothing.
    """
    from devops_cli.config import round_trip

    baseline = settings._loaded
    if baseline is None:
        baseline = Settings.model_validate({}).model_dump(mode="json")
    current = settings.model_dump(mode="json")
    changed = round_trip.changes(baseline, current)
    values = round_trip.leaves(current)
    for key in keys:
        path = tuple(_canonical_key(key).split("."))
        if path in values:
            changed.setdefault(path, values[path])
    if changed:
        _write_changes(target_path or get_active_config_path(), changed)
    # The writer knows the values changed, so it says so outright rather than leaving the
    # next load to infer it from a timestamp the filesystem may not yet have advanced.
    reset_settings_cache()


def _write_changes(dest_path: Path, changed: dict[tuple[str, ...], Any]) -> None:
    """Write the changed keys into `dest_path`, with its copy and its audit record."""
    from devops_cli.config import round_trip

    previous = dest_path.read_bytes() if dest_path.is_file() else None
    text = previous.decode("utf-8") if previous is not None else ""
    content = round_trip.edit(text, changed, name=str(dest_path)).encode("utf-8")
    _write_content(dest_path, previous, content)


def _write_content(
    dest_path: Path,
    previous: bytes | None,
    content: bytes,
    redact: Collection[tuple[str, ...]] = (),
) -> Path | None:
    """Write `content` into `dest_path` when it differs from the `previous` content: copy the file
    first, and then record the write in the audit log. Return the copy, or None when the write
    changes nothing or the file did not exist. `redact` names the key paths of the credentials
    that the write removes: no copy of the file holds their values afterwards (#2645)."""
    from devops_cli.config import write_history

    if content == previous:
        return None
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    backup = write_history.back_up(dest_path, redact)
    tmp = dest_path.with_suffix(".yaml.tmp")
    tmp.write_bytes(content)
    mode = stat.S_IMODE(dest_path.stat().st_mode) if dest_path.is_file() else 0o600
    os.chmod(tmp, mode)
    os.replace(tmp, dest_path)
    write_history.record_write(dest_path, previous, content, backup)
    return backup


def remove_config_key(
    key: str, target_path: Path | None = None, *, dry_run: bool = False
) -> ConfigKeyRemoval:
    """Remove the dotted `key` and its value from the active config file, or from `target_path`.

    The removal edits the text of the file (`round_trip`) and loads no settings, so it also removes
    a key that stops the settings from loading (#2201). It keeps every other line and comment. A
    write first copies the file beside itself, and then records the removed key in the audit log,
    as a save does. A copy shows the value of each credential that the removal takes out of the
    file, and of the same credential in each older copy, as `***REDACTED***`, so the removal leaves
    no copy that holds the credential (#2645). A dry run returns the same removal, with no copy,
    and writes nothing. The diff of the removal shows each credential as `***REDACTED***`. A key
    that the file does not hold raises ConfigurationError, and the file stays as it is.
    """
    import difflib

    from devops_cli.config import round_trip, write_history
    from devops_cli.models.config import ConfigKeyRemoval

    dest_path = target_path or get_active_config_path()
    previous = dest_path.read_bytes() if dest_path.is_file() else None
    text = previous.decode("utf-8") if previous is not None else ""
    found = round_trip.find(text, _canonical_key(key), name=str(dest_path))
    if found is None:
        raise ConfigurationError(
            ERRORS.config.key_not_in_file.format(path=dest_path, key=key), key=key
        )
    path, line = found
    content = round_trip.edit(text, {path: round_trip.ABSENT}, name=str(dest_path))
    # The diff shows no credential: it compares the file with every credential redacted to the
    # same file without the key. The diff cannot use `content`, which still holds a comment line
    # that holds the value of a credential, and which the redaction drops (#3218).
    shown = write_history.redact_credentials(
        previous or b"",
        write_history.credential_paths(previous, (), _SECRET_FIELDS, name=str(dest_path)),
        name=str(dest_path),
    ).decode("utf-8")
    shown_content = round_trip.edit(shown, {path: round_trip.ABSENT}, name=str(dest_path))
    diff = difflib.unified_diff(
        shown.splitlines(),
        shown_content.splitlines(),
        fromfile=str(dest_path),
        tofile=str(dest_path),
        n=0,
        lineterm="",
    )
    backup = None
    if not dry_run:
        credentials = write_history.credential_paths(
            previous, path, _SECRET_FIELDS, name=str(dest_path)
        )
        backup = _write_content(dest_path, previous, content.encode("utf-8"), credentials)
        reset_settings_cache()
    return ConfigKeyRemoval(
        path=str(dest_path),
        key=".".join(path),
        line=line,
        diff="".join(f"{diff_line}\n" for diff_line in diff),
        backup=str(backup) if backup is not None else None,
    )


# NOTE (Design Justification - SECURITY.md, principle 1): Every credential resolves through the single
# provider chain in `devops_cli.security.secrets`, which walks OS keyring -> Vault ->
# environment -> configuration in that fixed order and records an audit entry naming the
# provider that answered (never the value). Environment variables remain an intentional
# fallback for non-interactive CI runners. Previously each getter below carried its own
# hand-written ladder, so two secrets could disagree about precedence and no lookup was
# observable.
def _resolve(option: str, settings: Settings) -> str | None:
    """Resolve one managed credential through the unified provider chain."""
    from devops_cli.security.secrets import build_secret_registry, get_resolver

    ref = build_secret_registry()[option]
    # Bind the caller's settings so configuration-sourced values reflect this call, not a
    # snapshot captured when the process-wide resolver was first constructed.
    return get_resolver().resolve(ref, settings_source=lambda: settings)


def get_grafana_token(settings: Settings) -> str | None:
    """Resolve the Grafana API token, rejecting masked placeholder values."""
    token = _resolve("grafana.token", settings)
    return token if token and not token.startswith("*") else None


def get_grafana_password(settings: Settings) -> str | None:
    """Resolve the Grafana account password."""
    return _resolve("grafana.password", settings)


def get_argocd_token(settings: Settings) -> str | None:
    """Resolve the ArgoCD API token, rejecting masked placeholder values."""
    token = _resolve("argocd.token", settings)
    # A masked value indicates a redacted export was re-imported, not a usable token.
    return token if token and not token.startswith("*") else None


def get_argocd_password(settings: Settings) -> str | None:
    """Resolve the ArgoCD account password."""
    return _resolve("argocd.password", settings)


def get_renovate_github_app_private_key(settings: Settings) -> str | None:
    """Resolve the private key of the GitHub App that self-hosted Renovate acts as."""
    return _resolve("renovate.github_app_private_key", settings)


def get_service_github_app_private_key(settings: Settings) -> str | None:
    """Resolve the private key of the GitHub App that the roadmap Service acts as."""
    return _resolve("service.github_app.private_key", settings)


def get_tf_github_reader_private_key(settings: Settings) -> str | None:
    """Resolve the PEM private key of the `devops-settings-reader` GitHub App (#5320)."""
    return _resolve("tf.github_reader.private_key", settings)


def get_release_app_private_key(settings: Settings) -> str | None:
    """Resolve the private key of the release App, which `devops repos onboard` seals."""
    return _resolve("github.release_app_private_key", settings)


def get_ai_api_key(settings: Settings) -> str | None:
    """Resolve the AI provider API key."""
    return _resolve("ai.api_key", settings)


def get_qdrant_api_key(settings: Settings) -> str | None:
    """Resolve the Qdrant API key."""
    return _resolve("qdrant.api_key", settings)


def get_valkey_password(settings: Settings) -> str | None:
    """Resolve the Valkey password."""
    return _resolve("valkey.password", settings)


def get_roadmap_state_password(settings: Settings) -> str | None:
    """Resolve the password of the ACL user of the roadmap state Valkey."""
    return _resolve("roadmap.state.password", settings)


def get_roadmap_state_sweep_password(settings: Settings) -> str | None:
    """Resolve the password of the ACL user sweep of the roadmap state Valkey (#9468)."""
    return _resolve("roadmap.state.sweep_password", settings)


def get_roadmap_state_metrics_password(settings: Settings) -> str | None:
    """Resolve the password of the ACL user metrics of the roadmap state Valkey (#9468)."""
    return _resolve("roadmap.state.metrics_password", settings)


def get_roadmap_state_brain_password(settings: Settings) -> str | None:
    """Resolve the password of the ACL user brain of the roadmap state Valkey (#11622)."""
    return _resolve("roadmap.state.brain_password", settings)


def get_gitea_admin_password(settings: Settings) -> str | None:
    """Resolve the password of Gitea's admin user."""
    return _resolve("gitea.admin_password", settings)


def get_gitea_token(settings: Settings) -> str | None:
    """Resolve the Gitea API token, rejecting masked placeholder values."""
    token = _resolve("gitea.token", settings)
    return token if token and not token.startswith("*") else None


def get_gitea_argocd_token(settings: Settings) -> str | None:
    """The Gitea token for Argo CD repo-creds, read from the keyring (#1082)."""
    token = _resolve("gitea.argocd_token", settings)
    return token if token and not token.startswith("*") else None


def get_cloudflare_api_token(settings: Settings) -> str | None:
    """Resolve the Cloudflare API token."""
    return _resolve("cloudflare.api_token", settings)


def get_service_github_app_webhook_secret(settings: Settings) -> str | None:
    """Resolve the GitHub App webhook HMAC secret."""
    return _resolve("service.github_app.webhook_secret", settings)


def get_mcp_token(settings: Settings) -> str | None:
    """Resolve the bearer token of the streamable HTTP transport of `devops mcp serve`."""
    return _resolve("mcp.token", settings)


def get_roadmap_brain_token(settings: Settings) -> str | None:
    """Resolve the bearer token of the brain endpoint of `devops mcp serve --role brain`."""
    return _resolve("roadmap.brain.token", settings)


def get_service_api_cli_token(settings: Settings) -> str | None:
    """Resolve the token with which `devops roadmap service` reads the Service API.

    A stored value can keep the newline of a file. httpx refuses such a header value and its
    error prints the value, so the token is stripped."""
    return (_resolve("service.api.cli_token", settings) or "").strip() or None


def get_store_access_key_id(settings: Settings | None = None) -> str | None:
    """Resolve the content store S3 access key ID through keyring, Vault, or env."""
    return _resolve("store.access_key_id", settings or load_settings())


def get_store_secret_access_key(settings: Settings | None = None) -> str | None:
    """Resolve the content store S3 secret access key through keyring, Vault, or env."""
    return _resolve("store.secret_access_key", settings or load_settings())


def get_devcontainer_backup_password(settings: Settings) -> str | None:
    """Resolve the password of the restic repository of the agent state."""
    return _resolve("devcontainer.backup_password", settings)


def get_devcontainer_backup_access_key_id(settings: Settings) -> str | None:
    """Resolve the S3 access key ID for the restic repository of the agent state."""
    return _resolve("devcontainer.backup_access_key_id", settings)


def get_devcontainer_backup_secret_access_key(settings: Settings) -> str | None:
    """Resolve the S3 secret access key for the restic repository of the agent state."""
    return _resolve("devcontainer.backup_secret_access_key", settings)


def get_mcp_stage_token(settings: Settings | None = None) -> str | None:
    """Resolve the bearer token of the stage job MCP client."""
    active_settings = settings or load_settings()
    return _resolve("mcp.stage_token", active_settings)


def get_firecrawl_api_key(settings: Settings | None = None) -> str | None:
    """Resolve the Firecrawl web search API key."""
    active_settings = settings or load_settings()
    return _resolve("firecrawl.api_key", active_settings)


def get_openrouter_api_key(settings: Settings | None = None) -> str | None:
    """Resolve the OpenRouter API key."""
    active_settings = settings or load_settings()
    return _resolve("openrouter.api_key", active_settings)


def get_openrouter_management_key(settings: Settings | None = None) -> str | None:
    """Resolve the OpenRouter management key that the activity endpoint needs (#8342)."""
    active_settings = settings or load_settings()
    return _resolve("openrouter.management_key", active_settings)


def _canonical_key(key: str) -> str:
    """The settings key that a dotted key names: `otel.<field>` names `telemetry.<field>`."""
    return "telemetry." + key[5:] if key.startswith("otel.") else key


def dotted_get(settings: Settings, key: str) -> Any:
    """Get a config value by dotted key, e.g. 'github.default_org'."""
    return operator.attrgetter(_canonical_key(key))(settings)


def _field_keys(model: type[BaseModel], prefix: str = "") -> Iterator[str]:
    """The dotted key of each field of `model` that holds a value, in its sections at any depth."""
    for name, model_field in model.model_fields.items():
        annotation = model_field.annotation
        if isinstance(annotation, type) and issubclass(annotation, BaseModel):
            yield from _field_keys(annotation, f"{prefix}{name}.")
        else:
            yield f"{prefix}{name}"


def _config_keys() -> frozenset[str]:
    """Each key that `devops config set` takes: a settings field that holds a value, or a
    credential. Some credentials, such as `grafana.token`, have no settings field."""
    return frozenset(_field_keys(Settings)) | _SECRET_FIELDS


def is_config_key(key: str) -> bool:
    """Whether the dotted `key` names a settings field that holds a value, or a credential.

    A section, such as `ai` or `ai.tasks.chat`, holds no value of its own, so it is no config key.
    """
    return _canonical_key(key) in _config_keys()


def similar_config_keys(key: str) -> list[str]:
    """The config keys whose names are nearest to the dotted `key`, the nearest first."""
    import difflib

    return difflib.get_close_matches(_canonical_key(key), _config_keys())


def _coerce_setting_value(new_value: Any, is_list_field: bool) -> Any:
    """Split comma-separated strings for list fields, leaving other values for Pydantic validation."""
    if not (is_list_field and isinstance(new_value, str)):
        return new_value
    trimmed = new_value.strip()
    if trimmed.startswith("[") and trimmed.endswith("]"):
        parsed = _json_list(trimmed)
        if parsed is not None:
            return [str(item) for item in parsed if item]
    return [v.strip() for v in trimmed.split(",") if v.strip()]


def _json_list(text: str) -> list[Any] | None:
    """The JSON array that `text` holds, or None when it holds no JSON or no array."""
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, list) else None


def dotted_set(settings: Settings, key: str, value: Any) -> None:
    """Set a config value by dotted key, at any depth. Secret keys go to the OS keyring.

    `ai.tasks.chat.model` walks the nested sections; a key naming no field raises
    ConfigurationError rather than setting nothing.
    """
    if key in _SECRET_FIELDS:
        store_keyring_secret(_KEYRING_KEYS[key], value)
        return
    *path, field_name = _canonical_key(key).split(".")
    if not path:
        target = getattr(settings, field_name, None)
        if isinstance(target, BaseModel):
            raise ConfigurationError(
                f"Cannot set top-level section '{field_name}' directly to a string. "
                f"Use dotted key (e.g. '{field_name}.<field>').",
                key=field_name,
            )
        field_info = type(settings).model_fields.get(field_name)
        if field_info is None:
            raise ConfigurationError(f"Unknown configuration key '{key}'.", key=key)
        is_list = _is_list_annotation(field_info.annotation)
        coerced = _coerce_setting_value(value, is_list)
        try:
            setattr(settings, field_name, coerced)
        except ValidationError as exc:
            raise ConfigurationError(_format_validation_error(exc)) from exc
        return
    section = _settings_section(settings, path, key)
    field_info = type(section).model_fields.get(field_name)
    if field_info is None:
        raise ConfigurationError(f"Unknown configuration key '{key}'.", key=key)
    is_list = _is_list_annotation(field_info.annotation)
    coerced = _coerce_setting_value(value, is_list)
    try:
        setattr(section, field_name, coerced)
    except ValidationError as exc:
        raise ConfigurationError(_format_validation_error(exc, tuple(path))) from exc


def _settings_section(settings: Settings, path: list[str], key: str) -> BaseModel:
    """The nested settings model a dotted key's field belongs to."""
    section: BaseModel = settings
    for part in path:
        child = getattr(section, part, None)
        if not isinstance(child, BaseModel):
            raise ConfigurationError(f"Unknown configuration key '{key}'.", key=key)
        section = child
    return section
