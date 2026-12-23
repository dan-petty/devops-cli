"""The Secrets a cluster's stacks read, and where each of their values comes from.

One table, held as data, is the single list of what a cluster needs: `devops k8s push-secrets`
and `devops k8s deploy-stack` write every row from the workstation's keyring. The table is the
rows of `cluster-secrets.toml` of the environment tree, then the product rows `CLUSTER_SECRETS`.
`check_secret_key_refs` finds a `secretKeyRef` that names a key its row does not hold. Each row
lands with the item that adds the Secret's consumer.
"""

from __future__ import annotations

import secrets
import tomllib
import warnings
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal, Self
from urllib.parse import quote

import jwt
import yaml
from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    model_validator,
)

from devops_cli.config.constants import CONST_GITHUB_APP_PRIVATE_KEY_ENV
from devops_cli.config.defaults import DEFAULT_RAG_RESEARCH_COLLECTION
from devops_cli.config.env import credential
from devops_cli.exceptions.validation import ValidationError

if TYPE_CHECKING:
    from devops_cli.k8s.environment import EnvironmentTree

MANAGED_BY_LABEL = "app.kubernetes.io/managed-by"
MANAGED_BY_VALUE = "devops-cli"
FIELD_MANAGER = "devops-cli"

# Rows of `base` belong to the root kustomization, which every deploy-stack run applies.
BASE_STACK = "base"
# Stacks deploy-stack never deploys. Their rows are pushed wherever their namespace exists.
DETACHED_STACKS: tuple[str, ...] = ("devops",)

# Generated values nobody types live under keyring-only keys; no Settings option reads them.
LLM_GATEWAY_MASTER_KEY = "llm_gateway_master_key"
# The password of devops-cli's cache Valkey in the cluster (#1655). A workstation's
# `valkey.password` is the password of the Valkey that its own `valkey.url` names.
DEVOPS_CACHE_VALKEY_AUTH_KEY = "valkey_devops_password"
# The password of each ACL role user of devops-cli's cache Valkey (#4704). No Settings option reads
# them: the pod reads them from the aclfile, and a process that sends a role sends its password as
# `valkey.password`. Each role user reaches only the key patterns of its role.
DEVOPS_CACHE_VALKEY_SWEEP_KEY = "valkey_devops_sweep"
DEVOPS_CACHE_VALKEY_BRAIN_KEY = "valkey_devops_brain"
DEVOPS_CACHE_VALKEY_AGENT_KEY = "valkey_devops_agent"
DEVOPS_CACHE_VALKEY_METRICS_KEY = "valkey_devops_metrics"
# The aclfile of devops-cli's cache Valkey, built from the password of `default` and from the four
# role passwords (#4704, #6600). `default` is off; `sweep` writes roadmap, gh, rag, brain and
# threat_intel keys; `brain` writes brain keys and reads roadmap keys; `agent` writes rag keys and
# reads brain fact keys; and `metrics` holds only the nine commands of the exporter scrape.
DEVOPS_CACHE_VALKEY_ACL_TEMPLATE = (
    "user default off >{password}\n"
    "user sweep on >{sweep} ~valkey:roadmap:* ~valkey:gh:* ~valkey:rag:* "
    "~valkey:brain:* ~valkey:threat_intel:* +@all -@dangerous\n"
    "user brain on >{brain} ~valkey:brain:* %R~valkey:roadmap:* +@all -@dangerous\n"
    "user agent on >{agent} ~valkey:rag:* %R~valkey:brain:v1:fact:* +@all -@dangerous\n"
    "user metrics on >{metrics} +info +config|get +latency|latest +latency|histogram "
    "+slowlog|len +slowlog|get +commandlog|len +command|info +client|setname\n"
)
# The password of each ACL user of `valkey-roadmap`, the Valkey of the shared state of the roadmap
# jobs (#7294, ADR 0047). No Settings option reads them: the pod reads them from the
# aclfile, and a process that sends a user sends its password as `roadmap.state.password`.
ROADMAP_STATE_VALKEY_BRAIN_KEY = "valkey_roadmap_brain"
ROADMAP_STATE_VALKEY_BRAINMCP_KEY = "valkey_roadmap_brainmcp"
ROADMAP_STATE_VALKEY_AGENT_KEY = "valkey_roadmap_agent"
ROADMAP_STATE_VALKEY_METRICS_KEY = "valkey_roadmap_metrics"
ROADMAP_STATE_VALKEY_ROUTER_KEY = "valkey_roadmap_router"
ROADMAP_STATE_VALKEY_SWEEP_KEY = "valkey_roadmap_sweep"
# The aclfile of `valkey-roadmap`, built from the six passwords (#7294, #4563, #9691). The
# instance has no old client, so the user `default` is off from the first start. A key pattern
# cannot negate, so each kind of brain key has its own pattern. `brain` (the upkeep) reads and
# writes `roadmap:v1:brain-*` and reads the maintenance pause. `brainmcp` (the brain server)
# reads the entries, the denies, the revision, the run records, the pending hashes and the job
# digests, which it measures with MEMORY USAGE for the caps and the state gauges (#10904), and
# writes only the pending hash and the rate windows of a workstation. `agent` reads the nine old
# kinds with read commands only and the pause. `metrics` holds no key pattern and each command
# that redis_exporter sends at a scrape (#6600). `router`, the user of the Service pod (#4563),
# writes the old kinds, the request windows, the GraphQL hold, the halt, the delivery marks, the
# sentinel, the pause and the run records of the Service Jobs (#4589). `sweep`, the user of a
# Job that sends GitHub requests and of the sweep and metrics Workflows, writes the request
# windows, the hold, the halt, the schedule, intake, release, failures, record and sweep locks,
# item read models (with `+rename`), run records, pending hash and job rate windows, and reads
# the sentinel, the old kinds, the job digest, the denies and the pause (#4563, #4574, #11133).
# Neither `router` nor `sweep` holds `roadmap:v1:brain-*`.
ROADMAP_STATE_VALKEY_ACL_TEMPLATE = (
    "user default off\n"
    "user brain on >{brain} ~roadmap:v1:brain-* %R~roadmap:pause +@all -@dangerous "
    "+info +bgsave +bgrewriteaof\n"
    "user brainmcp on >{brainmcp} %R~roadmap:v1:brain-entries* %R~roadmap:v1:brain-deny* "
    "%R~roadmap:v1:brain-rev %R~roadmap:v1:brain-run* %R~roadmap:v1:brain-pending-* "
    "%R~roadmap:v1:brain-item:* %R~roadmap:v1:brain-tool:* %R~roadmap:v1:brain-ref:* "
    "%R~roadmap:v1:brain-jobdigest* ~roadmap:v1:brain-pending-ws* ~roadmap:v1:brain-limits:ws:* "
    "+@read +@write +@transaction +@scripting +@connection -@dangerous +info\n"
    "user agent on >{agent} %R~roadmap:v1:brain-item* %R~roadmap:v1:brain-tool* "
    "%R~roadmap:v1:brain-ref* %R~roadmap:v1:brain-sync* %R~roadmap:v1:brain-events* "
    "%R~roadmap:v1:brain-proposal* %R~roadmap:v1:brain-insight* %R~roadmap:v1:brain-judged* "
    "%R~roadmap:v1:brain-run* %R~roadmap:pause +@read +@connection -@dangerous\n"
    "user metrics on >{metrics} +info +config|get +latency|latest +latency|histogram "
    "+slowlog|len +slowlog|get +commandlog|len +command|info +client|setname\n"
    "user router on >{router} ~roadmap:v1:brain-item* ~roadmap:v1:brain-tool* "
    "~roadmap:v1:brain-ref* ~roadmap:v1:brain-sync* ~roadmap:v1:brain-events* "
    "~roadmap:v1:brain-proposal* ~roadmap:v1:brain-insight* ~roadmap:v1:brain-judged* "
    "~roadmap:v1:brain-run* ~roadmap:v1:limits:* ~roadmap:v1:hold:* "
    "~roadmap:v1:halt:* ~roadmap:v1:delivery:* ~roadmap:v1:sentinel ~roadmap:pause "
    "~roadmap:v1:sched:* ~roadmap:v1:intake:* ~roadmap:v1:release:* ~roadmap:v1:failures:* "
    "~roadmap:v1:lock:record:* ~roadmap:v1:item:* ~roadmap:v1:items:* "
    "~roadmap:v1:run:* ~roadmap:v1:runs:* +@all -@dangerous +rename\n"
    "user sweep on >{sweep} ~roadmap:v1:limits:* ~roadmap:v1:hold:* ~roadmap:v1:halt:* "
    "~roadmap:v1:sched:* ~roadmap:v1:intake:* ~roadmap:v1:release:* ~roadmap:v1:failures:* "
    "~roadmap:v1:lock:record:* ~roadmap:v1:lock:sweep:* ~roadmap:v1:absent:* "
    "~roadmap:v1:item:* ~roadmap:v1:items:* ~roadmap:v1:run:* ~roadmap:v1:runs:* "
    "%R~roadmap:v1:sentinel %R~roadmap:v1:brain-item* %R~roadmap:v1:brain-tool* "
    "%R~roadmap:v1:brain-ref* %R~roadmap:v1:brain-sync* %R~roadmap:v1:brain-events* "
    "%R~roadmap:v1:brain-proposal* %R~roadmap:v1:brain-insight* %R~roadmap:v1:brain-judged* "
    "%R~roadmap:v1:brain-run* %R~roadmap:v1:brain-jobdigest* %R~roadmap:v1:brain-deny* "
    "~roadmap:v1:brain-pending-job* ~roadmap:v1:brain-limits:job:* %R~roadmap:pause "
    "+@all -@dangerous +info +rename\n"
)
# LiteLLM refuses a master key without this prefix.
LITELLM_KEY_PREFIX = "sk-"
# The database password of Mattermost on CloudNativePG (#1391).
MATTERMOST_DB_AUTH_KEY = "mattermost_db_password"
_BASIC_AUTH_SECRET_TYPE: SecretType = "kubernetes.io/basic-auth"  # noqa: S105  # Kubernetes Secret type, not a credential
# The server secret of SearXNG (#3924). No Settings option reads it: only the pod does.
SEARXNG_SERVER_KEY = "searxng_secret_key"
# The password of the OpenMetrics endpoint of SearXNG (#4201). No Settings option reads it: the
# render-settings init container writes it into the settings file, and the scrape reads it.
SEARXNG_METRICS_AUTH_KEY = "searxng_metrics_password"
# The token that Grafana sends to its image renderer (#5185). No Settings option reads it: only
# the two pods do.
GRAFANA_RENDERER_AUTH_KEY = "grafana_renderer_token"
# The secret_key that Grafana uses to sign session cookies and CSRF tokens (#5697).
GRAFANA_SECURITY_KEY = "grafana_secret_key"
# The password of the admin UI of the object store (#4750). No Settings option reads it: a person
# reads it from the keyring to sign in through a port-forward.
SEAWEEDFS_ADMIN_AUTH_KEY = "seaweedfs_admin_password"
# The identities file of the S3 gateway of the object store: no identity. With a file, SeaweedFS
# refuses each request that no identity allows, and it adds the identities that the filer keeps:
# those of the admin UI, and identity `anonymous` of the anonymous read of the store buckets
# (object-store/buckets.yaml of the environment tree). With no file and no identity in the filer
# it allows every request.
SEAWEEDFS_S3_NO_IDENTITIES = '{"identities": []}'
# Read-only bearer tokens for the roadmap Service API (#4586, ADR 0029). Each reader gets its own
# keyring-only generated token, and `DEVOPS_CLI_SERVICE_API_TOKENS` derives their JSON map.
ROADMAP_API_GRAFANA_AUTH_KEY = "roadmap_api_token_grafana"
ROADMAP_API_STARTPAGE_AUTH_KEY = "roadmap_api_token_startpage"
ROADMAP_API_CLI_AUTH_KEY = "roadmap_api_token_cli"


@dataclass(frozen=True)
class KeyringSource:
    """A keyring entry. `option` names the managed credential it backs; None for keyring-only."""

    key: str
    option: str | None = None
    multi_line: bool = False

    @classmethod
    def for_credential(cls, option: str, *, multi_line: bool = False) -> KeyringSource:
        """The keyring entry of the managed credential `option`, as `CREDENTIALS` names it."""
        return cls(credential(option).keyring_name, option, multi_line=multi_line)

    @property
    def label(self) -> str:
        """How output names the source, never its value."""
        return f"keyring {self.key}"


@dataclass(frozen=True)
class SettingSource:
    """A non-secret setting, such as a username."""

    option: str

    @property
    def label(self) -> str:
        """How output names the source."""
        return f"setting {self.option}"


@dataclass(frozen=True)
class LiteralSource:
    """A fixed, non-secret value, such as a URL."""

    value: str

    @property
    def label(self) -> str:
        """How output names the source."""
        return "literal"


PlainSource = KeyringSource | SettingSource | LiteralSource


@dataclass(frozen=True)
class DerivedSource:
    """A value built from other values of the same push, and never stored on its own.

    `template` is a `str.format` template whose fields name `inputs`. The push resolves every
    entry that is not derived first, so an input reads the value the push adopts or generates.
    Each input's value fills its field quoted with `urllib.parse.quote(..., safe="")`, so a
    credential in a URL keeps its own characters.
    """

    template: str
    inputs: Mapping[str, PlainSource] = field(hash=False)

    @property
    def label(self) -> str:
        """How output names the source: its inputs, never their values."""
        return "derived from " + ", ".join(source.label for source in self.inputs.values())

    def build(self, values: Mapping[str, str]) -> str:
        """The value, from the value of each input."""
        return self.template.format_map(
            {name: quote(values[name], safe="") for name in self.inputs}
        )


@dataclass(frozen=True)
class QdrantJwtSource:
    """A collection-scoped HS256 JWT derived from the Qdrant admin key (#4015).

    Qdrant 1.9.0 and later validate an HS256 token signed with the admin key whose `access` claim
    grants read or read-write access on one collection. The token carries no `exp` claim so it is
    deterministic for one signing key and rotates whenever the admin key rotates.
    """

    signing_key: PlainSource
    collection: str
    access: Literal["r", "rw"] = "rw"

    @property
    def inputs(self) -> Mapping[str, PlainSource]:
        return {"signing_key": self.signing_key}

    @property
    def label(self) -> str:
        """How output names the source: its collection, access and input, never key material."""
        return f"derived Qdrant JWT ({self.collection} {self.access}) from {self.signing_key.label}"

    def build(self, values: Mapping[str, str]) -> str:
        """Sign the collection-scoped HS256 JWT with the resolved signing key."""
        payload: dict[str, Any] = {
            "access": [{"collection": self.collection, "access": self.access}]
        }
        with warnings.catch_warnings():
            # Adopted cluster admin keys may be shorter than 32 bytes; Qdrant signs with the
            # exact configured api-key string regardless of length.
            warnings.simplefilter("ignore", jwt.InsecureKeyLengthWarning)
            return str(jwt.encode(payload, values["signing_key"], algorithm="HS256"))


DerivedLikeSource = DerivedSource | QdrantJwtSource
SecretSource = PlainSource | DerivedLikeSource
# The Secret types the table writes. Kubernetes takes any other type as a custom one, so a
# typo would reach the cluster unseen; a row that needs another built-in type adds it here.
SecretType = Literal["Opaque", "kubernetes.io/basic-auth"]


@dataclass(frozen=True)
class SecretGenerator:
    """How a value nobody types is made: `prefix` and then `nbytes` random bytes, encoded."""

    encoding: Literal["hex", "urlsafe"]
    nbytes: int
    prefix: str = ""

    def generate(self) -> str:
        """A new random value from the standard library's `secrets`."""
        encode = secrets.token_hex if self.encoding == "hex" else secrets.token_urlsafe
        return self.prefix + encode(self.nbytes)


@dataclass(frozen=True)
class SecretKeyRef:
    """One key of one Secret."""

    namespace: str
    name: str
    key: str

    def __str__(self) -> str:
        return f"{self.namespace}/{self.name} {self.key}"


@dataclass(frozen=True)
class SecretEntry:
    """One key of a cluster Secret and how its value is resolved.

    A keyring value the keyring lacks is adopted from the live `adopt_from` key (the entry's
    own key when None), else made by `generator`; otherwise a required entry fails and an
    optional one is skipped. With `adopt` False, the push never takes a live value into the
    keyring: when the keyring entry is empty, it keeps the live value. A derived value is never
    adopted or generated. Every value must start with `value_prefix`.
    """

    key: str
    source: SecretSource
    required: bool = True
    generator: SecretGenerator | None = None
    adopt_from: SecretKeyRef | None = None
    value_prefix: str = ""
    adopt: bool = True


@dataclass(frozen=True)
class Workload:
    """A workload `kubectl rollout restart` accepts."""

    kind: Literal["deployment", "statefulset", "daemonset"]
    name: str

    def __str__(self) -> str:
        return f"{self.kind}/{self.name}"


@dataclass(frozen=True)
class ClusterSecret:
    """A Secret the cluster needs, its type, the stack it belongs to and the workloads that
    read it. Kubernetes cannot change the type of a Secret, so a row names it before its first
    push."""

    namespace: str
    name: str
    stack: str
    entries: tuple[SecretEntry, ...]
    restarts: tuple[Workload, ...] = ()
    labels: dict[str, str] = field(default_factory=dict)
    change_note: str = ""
    secret_type: SecretType = "Opaque"  # noqa: S105  # Kubernetes Secret type, not a credential
    gate_namespace: str | None = None

    @property
    def ref(self) -> str:
        """`namespace/name`."""
        return f"{self.namespace}/{self.name}"

    def manifest_labels(self) -> dict[str, str]:
        """The labels every pushed Secret carries, with its own."""
        return {**self.labels, MANAGED_BY_LABEL: MANAGED_BY_VALUE}


MCP_SERVER_ENV_NAME = "DEVOPS_CLI_MCP_TOKEN"
_MCP_TOKEN = KeyringSource.for_credential("mcp.token")
_ROADMAP_API_CLI_TOKEN = KeyringSource.for_credential("service.api.cli_token")
_DEVOPS_CACHE_VALKEY_AUTH = KeyringSource(DEVOPS_CACHE_VALKEY_AUTH_KEY)
_DEVOPS_CACHE_VALKEY_GENERATOR = SecretGenerator("hex", 32)
_DEVOPS_CACHE_VALKEY_SWEEP = KeyringSource(DEVOPS_CACHE_VALKEY_SWEEP_KEY)
_DEVOPS_CACHE_VALKEY_BRAIN = KeyringSource(DEVOPS_CACHE_VALKEY_BRAIN_KEY)
_DEVOPS_CACHE_VALKEY_AGENT = KeyringSource(DEVOPS_CACHE_VALKEY_AGENT_KEY)
_DEVOPS_CACHE_VALKEY_METRICS = KeyringSource(DEVOPS_CACHE_VALKEY_METRICS_KEY)
_DEVOPS_CACHE_VALKEY_ACL = DerivedSource(
    DEVOPS_CACHE_VALKEY_ACL_TEMPLATE,
    {
        "password": _DEVOPS_CACHE_VALKEY_AUTH,
        "sweep": _DEVOPS_CACHE_VALKEY_SWEEP,
        "brain": _DEVOPS_CACHE_VALKEY_BRAIN,
        "agent": _DEVOPS_CACHE_VALKEY_AGENT,
        "metrics": _DEVOPS_CACHE_VALKEY_METRICS,
    },
)

# The collection that the brain endpoint reads for its docs tier, and the keyring entry of its
# embedding-only gateway key (#9693).
_BRAIN_RAG_COLLECTION = "devops_rag"
BRAIN_MCP_EMBEDDING_KEY = "roadmap_brain_embedding_key"
_BRAIN_MCP_EMBEDDING_KEY = KeyringSource(BRAIN_MCP_EMBEDDING_KEY)

_ROADMAP_STATE_VALKEY_GENERATOR = SecretGenerator("hex", 32)
_ROADMAP_STATE_VALKEY_BRAIN = KeyringSource(ROADMAP_STATE_VALKEY_BRAIN_KEY)
_ROADMAP_STATE_VALKEY_BRAINMCP = KeyringSource(ROADMAP_STATE_VALKEY_BRAINMCP_KEY)
_ROADMAP_STATE_VALKEY_AGENT = KeyringSource(ROADMAP_STATE_VALKEY_AGENT_KEY)
_ROADMAP_STATE_VALKEY_METRICS = KeyringSource(ROADMAP_STATE_VALKEY_METRICS_KEY)
# The users that #4563 adds take URL-safe passwords, as the token of the MCP server does (owner
# decision of 2026-11-11 in #4563).
_ROADMAP_STATE_VALKEY_URLSAFE_GENERATOR = SecretGenerator("urlsafe", 32)
_ROADMAP_STATE_VALKEY_ROUTER = KeyringSource(ROADMAP_STATE_VALKEY_ROUTER_KEY)
_ROADMAP_STATE_VALKEY_SWEEP = KeyringSource(ROADMAP_STATE_VALKEY_SWEEP_KEY)
_ROADMAP_STATE_VALKEY_ACL = DerivedSource(
    ROADMAP_STATE_VALKEY_ACL_TEMPLATE,
    {
        "brain": _ROADMAP_STATE_VALKEY_BRAIN,
        "brainmcp": _ROADMAP_STATE_VALKEY_BRAINMCP,
        "agent": _ROADMAP_STATE_VALKEY_AGENT,
        "metrics": _ROADMAP_STATE_VALKEY_METRICS,
        "router": _ROADMAP_STATE_VALKEY_ROUTER,
        "sweep": _ROADMAP_STATE_VALKEY_SWEEP,
    },
)


class WorkloadModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["deployment", "statefulset", "daemonset"]
    name: str


class GeneratorModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    encoding: Literal["hex", "urlsafe"]
    nbytes: int
    prefix: str = ""


class AdoptFromModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    namespace: str
    name: str
    key: str


class KeyringSourceModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str
    option: str | None = None
    multi_line: bool = False


class SettingSourceModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    option: str


class LiteralSourceModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: str


class DerivedInputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    keyring: KeyringSourceModel | None = None
    setting: SettingSourceModel | None = None
    literal: LiteralSourceModel | None = None

    @model_validator(mode="after")
    def validate_one_source(self) -> Self:
        sources = [self.keyring, self.setting, self.literal]
        if sum(1 for s in sources if s is not None) != 1:
            raise ValueError("derived input must specify exactly one of: keyring, setting, literal")
        return self


class DerivedSourceModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    template: str
    inputs: dict[str, DerivedInputModel] = Field(default_factory=dict)


class SecretEntryModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str
    required: bool = True
    value_prefix: str = ""
    keyring: KeyringSourceModel | None = None
    setting: SettingSourceModel | None = None
    literal: LiteralSourceModel | None = None
    derived: DerivedSourceModel | None = None
    generator: GeneratorModel | None = None
    adopt_from: AdoptFromModel | None = None

    @model_validator(mode="after")
    def validate_one_source(self) -> Self:
        sources = [self.keyring, self.setting, self.literal, self.derived]
        if sum(1 for s in sources if s is not None) != 1:
            raise ValueError(
                "secret entry must specify exactly one of: keyring, setting, literal, derived"
            )
        return self


class SecretTableModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    namespace: str
    name: str
    stack: str
    restarts: list[WorkloadModel] = Field(default_factory=list)
    labels: dict[str, str] = Field(default_factory=dict)
    change_note: str = ""
    secret_type: SecretType = "Opaque"  # noqa: S105  # Kubernetes Secret type, not a credential
    gate_namespace: str | None = None
    entry: list[SecretEntryModel] = Field(
        default_factory=list, validation_alias=AliasChoices("entry", "entries")
    )


class ClusterSecretsFileModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    secret: list[SecretTableModel] = Field(
        default_factory=list, validation_alias=AliasChoices("secret", "secrets")
    )


_CLUSTER_SECRETS_ADAPTER: TypeAdapter[ClusterSecretsFileModel] = TypeAdapter(
    ClusterSecretsFileModel
)


def _build_plain_source(input_model: DerivedInputModel) -> PlainSource:
    if input_model.keyring is not None:
        return KeyringSource(
            input_model.keyring.key,
            input_model.keyring.option,
            multi_line=input_model.keyring.multi_line,
        )
    if input_model.setting is not None:
        return SettingSource(input_model.setting.option)
    if input_model.literal is not None:
        return LiteralSource(input_model.literal.value)
    raise ValidationError("derived input has no source")


def _build_secret_entry(entry: SecretEntryModel) -> SecretEntry:
    source: SecretSource
    if entry.keyring is not None:
        source = KeyringSource(
            entry.keyring.key,
            entry.keyring.option,
            multi_line=entry.keyring.multi_line,
        )
    elif entry.setting is not None:
        source = SettingSource(entry.setting.option)
    elif entry.literal is not None:
        source = LiteralSource(entry.literal.value)
    elif entry.derived is not None:
        inputs = {k: _build_plain_source(v) for k, v in entry.derived.inputs.items()}
        source = DerivedSource(entry.derived.template, inputs)
    else:
        raise ValidationError("entry has no source")

    generator = (
        SecretGenerator(
            entry.generator.encoding,
            entry.generator.nbytes,
            prefix=entry.generator.prefix,
        )
        if entry.generator
        else None
    )
    adopt_from = (
        SecretKeyRef(
            entry.adopt_from.namespace,
            entry.adopt_from.name,
            entry.adopt_from.key,
        )
        if entry.adopt_from
        else None
    )
    return SecretEntry(
        key=entry.key,
        source=source,
        required=entry.required,
        generator=generator,
        adopt_from=adopt_from,
        value_prefix=entry.value_prefix,
    )


def _build_cluster_secret(table: SecretTableModel) -> ClusterSecret:
    restarts = tuple(Workload(w.kind, w.name) for w in table.restarts)
    entries = tuple(_build_secret_entry(e) for e in table.entry)
    return ClusterSecret(
        namespace=table.namespace,
        name=table.name,
        stack=table.stack,
        entries=entries,
        restarts=restarts,
        labels=table.labels,
        change_note=table.change_note,
        secret_type=table.secret_type,
        gate_namespace=table.gate_namespace,
    )


def load_cluster_secrets(path: Path) -> tuple[ClusterSecret, ...]:
    """Read a cluster-secrets.toml file and build existing ClusterSecret dataclasses."""
    with path.open("rb") as f:
        data = tomllib.load(f)
    validated = _CLUSTER_SECRETS_ADAPTER.validate_python(data)
    return tuple(_build_cluster_secret(table) for table in validated.secret)


def load_cluster_secrets_table(
    env: EnvironmentTree | None = None,
    *,
    k8s_dir: Path | None = None,
) -> tuple[ClusterSecret, ...]:
    """The full cluster Secret table: the rows of `cluster-secrets.toml` of the environment tree
    (`env`, else the tree of `k8s_dir`, else the one that `resolve_environment` finds), then the
    product rows.

    Raises:
        ConfigurationError: no tree is known, or the tree has no `cluster-secrets.toml`.
    """
    if env is None:
        from devops_cli.k8s.environment import resolve_environment

        env = resolve_environment(k8s_dir)
    return (*load_cluster_secrets(env.require(env.cluster_secrets)), *CLUSTER_SECRETS)


CLUSTER_SECRETS: tuple[ClusterSecret, ...] = (
    # The ACL users of devops-cli's cache Valkey, which the Service and the cluster jobs send from
    # Secret devops/devops-cli (#1655, #4704, #6600). The pod mounts key `users.acl` at /run/valkey
    # and starts valkey-server with `--aclfile`, and the exporter scrapes as `metrics`. `default`
    # is off (#6600), and clients adopt role passwords from this Secret into `devops/devops-cli`.
    ClusterSecret(
        namespace="llm",
        name="valkey-devops-auth",
        stack="llm",
        entries=(
            SecretEntry(
                "password",
                _DEVOPS_CACHE_VALKEY_AUTH,
                generator=_DEVOPS_CACHE_VALKEY_GENERATOR,
            ),
            SecretEntry(
                "sweep",
                _DEVOPS_CACHE_VALKEY_SWEEP,
                generator=_DEVOPS_CACHE_VALKEY_GENERATOR,
            ),
            SecretEntry(
                "brain",
                _DEVOPS_CACHE_VALKEY_BRAIN,
                generator=_DEVOPS_CACHE_VALKEY_GENERATOR,
            ),
            SecretEntry(
                "agent",
                _DEVOPS_CACHE_VALKEY_AGENT,
                generator=_DEVOPS_CACHE_VALKEY_GENERATOR,
            ),
            SecretEntry(
                "metrics",
                _DEVOPS_CACHE_VALKEY_METRICS,
                generator=_DEVOPS_CACHE_VALKEY_GENERATOR,
            ),
            SecretEntry("users.acl", _DEVOPS_CACHE_VALKEY_ACL),
        ),
        restarts=(Workload("deployment", "valkey-devops"),),
        labels={"app.kubernetes.io/name": "valkey-devops"},
    ),
    # The ACL users of `valkey-roadmap` (#7294). The pod mounts key `users.acl` as its aclfile
    # (k8s/devops/valkey-roadmap), and the exporter scrapes as `metrics`. A client pod reads the
    # key of its user as `DEVOPS_CLI_ROADMAP_STATE_PASSWORD`: the roadmap Service pod reads key
    # `brain` at its start (#4676), so a change restarts it after the store.
    ClusterSecret(
        namespace="devops",
        name="valkey-roadmap-auth",
        stack="devops",
        entries=(
            SecretEntry(
                "brain",
                _ROADMAP_STATE_VALKEY_BRAIN,
                generator=_ROADMAP_STATE_VALKEY_GENERATOR,
            ),
            SecretEntry(
                "brainmcp",
                _ROADMAP_STATE_VALKEY_BRAINMCP,
                generator=_ROADMAP_STATE_VALKEY_URLSAFE_GENERATOR,
            ),
            SecretEntry(
                "agent",
                _ROADMAP_STATE_VALKEY_AGENT,
                generator=_ROADMAP_STATE_VALKEY_GENERATOR,
            ),
            SecretEntry(
                "metrics",
                _ROADMAP_STATE_VALKEY_METRICS,
                generator=_ROADMAP_STATE_VALKEY_GENERATOR,
            ),
            SecretEntry(
                "router",
                _ROADMAP_STATE_VALKEY_ROUTER,
                generator=_ROADMAP_STATE_VALKEY_URLSAFE_GENERATOR,
            ),
            SecretEntry(
                "sweep",
                _ROADMAP_STATE_VALKEY_SWEEP,
                generator=_ROADMAP_STATE_VALKEY_URLSAFE_GENERATOR,
            ),
            SecretEntry("users.acl", _ROADMAP_STATE_VALKEY_ACL),
        ),
        restarts=(
            Workload("deployment", "valkey-roadmap"),
            Workload("deployment", "roadmap-service"),
        ),
        labels={
            "app.kubernetes.io/name": "valkey",
            "app.kubernetes.io/instance": "valkey-roadmap",
        },
    ),
    # The bearer token of the MCP server, which refuses to start without it. The pod reads the
    # token at start, so a change restarts it. The server accepts one token, so the keys of the
    # stage and implement clients in Secret devops/devops-cli read the same keyring entry.
    # The Argo CD and Grafana tokens come from credentials of the MCP server only (#9750). They
    # never come from `argocd.token` or `grafana.token`, which give the admin access of the person
    # who runs the push. Each client of /planning/mcp acts with the tokens of the pod. Without
    # `grafana.mcp_token`, the pod reads Grafana as the anonymous user. The two token keys never
    # adopt a live value, because a push older than #9750 wrote the admin tokens there. With an
    # empty keyring entry, the push keeps the live value and stores no copy (#9778). The token
    # commands of k8s/README.md replace an old admin token.
    ClusterSecret(
        namespace="devops",
        name="mcp-server",
        stack="devops",
        entries=(
            SecretEntry(
                MCP_SERVER_ENV_NAME,
                _MCP_TOKEN,
                generator=SecretGenerator("urlsafe", 32),
            ),
            SecretEntry(
                "DEVOPS_CLI_ARGOCD_TOKEN",
                KeyringSource.for_credential("argocd.mcp_token"),
                required=False,
                adopt=False,
            ),
            SecretEntry(
                "DEVOPS_CLI_GRAFANA_TOKEN",
                KeyringSource.for_credential("grafana.mcp_token"),
                required=False,
                adopt=False,
            ),
        ),
        restarts=(Workload("deployment", "mcp-server"),),
        labels={"app.kubernetes.io/name": "mcp-server"},
    ),
    # The four credentials of Deployment `brain-mcp` (#9693, decision 6 of #9643). The keys are the
    # variables of the credentials that the pod reads, so the exact-value gate covers each secret
    # of the process. The pod holds no other Secret: no Argo CD token, no Grafana token and no
    # `mcp.token`. The token is `roadmap.brain.token`. The password is the one of the Valkey ACL
    # user `brainmcp`. The Qdrant value is a JWT that reads `devops_rag` only. The gateway key is a
    # virtual key for the embedding model only, which an agent makes in the gateway and keeps in
    # its own keyring entry; it is never `ai.api_key` of the person who pushes. The key is optional
    # for the push, as the tokens of `mcp-server` are: with an empty entry the push keeps the live
    # value, so a push of the whole stack does not fail where no agent made the key yet. No External
    # Secrets copy of this Secret goes to another namespace.
    ClusterSecret(
        namespace="devops",
        name="brain-mcp",
        stack="devops",
        entries=(
            SecretEntry(
                "DEVOPS_CLI_ROADMAP_BRAIN_TOKEN",
                KeyringSource.for_credential("roadmap.brain.token"),
                generator=SecretGenerator("urlsafe", 32),
            ),
            SecretEntry("DEVOPS_CLI_ROADMAP_STATE_PASSWORD", _ROADMAP_STATE_VALKEY_BRAINMCP),
            SecretEntry(
                "DEVOPS_CLI_QDRANT_API_KEY",
                QdrantJwtSource(
                    signing_key=KeyringSource.for_credential("qdrant.api_key"),
                    collection=_BRAIN_RAG_COLLECTION,
                    access="r",
                ),
            ),
            SecretEntry(
                "DEVOPS_CLI_AI_API_KEY",
                _BRAIN_MCP_EMBEDDING_KEY,
                required=False,
                adopt=False,
            ),
        ),
        restarts=(Workload("deployment", "brain-mcp"),),
        labels={"app.kubernetes.io/name": "brain-mcp"},
    ),
    # The SSH key of the Ansible runs of WorkflowTemplate `infra-drift` and of the `agent`
    # container of the infra rows (#5129, #7428, #9286). The drift pod mounts the Secret read-only
    # at /secrets/ssh, and `agent` of a runner Job of the rows infra-plan and infra-apply mounts it
    # read-only at /home/devops/.ssh and reads key `id_ed25519` in
    # ANSIBLE_SSH_PRIVATE_KEY_FILE. A person stores the private key with
    # `devops config set infra.ssh_private_key --from-file`, which keeps its last newline: OpenSSH
    # refuses a key without it. Each pod mounts the Secret at its start, so no workload restarts.
    # A push with no key skips it, and it writes the other Secrets of the stack.
    ClusterSecret(
        namespace="devops",
        name="infra-ssh-key",
        stack="devops",
        entries=(
            SecretEntry(
                "id_ed25519",
                KeyringSource.for_credential("infra.ssh_private_key", multi_line=True),
                required=False,
            ),
        ),
        labels={"app.kubernetes.io/name": "infra-drift"},
    ),
    # The GitHub App that self-hosted Renovate acts as (#4905). The keys are the variables of the
    # settings, so the token init container of CronJob `renovate` takes the Secret with `envFrom`
    # and `devops gh app-token --app renovate` reads it. Each run reads the Secret at its start,
    # so no workload restarts. A person types each value, so the push makes none. Renovate is an
    # optional feature: a push with no Renovate settings skips the keys and writes no Secret.
    ClusterSecret(
        namespace="devops",
        name="renovate",
        stack="devops",
        entries=(
            SecretEntry(
                "DEVOPS_CLI_RENOVATE_GITHUB_APP_ID",
                SettingSource("renovate.github_app_id"),
                required=False,
            ),
            SecretEntry(
                "DEVOPS_CLI_RENOVATE_GITHUB_APP_INSTALLATION_ID",
                SettingSource("renovate.github_app_installation_id"),
                required=False,
            ),
            SecretEntry(
                "DEVOPS_CLI_RENOVATE_GITHUB_APP_PRIVATE_KEY",
                KeyringSource.for_credential("renovate.github_app_private_key", multi_line=True),
                required=False,
            ),
        ),
        labels={"app.kubernetes.io/name": "renovate"},
    ),
    ClusterSecret(
        namespace="devops",
        name="devops-cli",
        stack="devops",
        entries=(
            # The GitHub App's private key: a pod whose environment holds it acts as the App
            # (ADR 0059). A person stores it with `devops config set --from-file`.
            SecretEntry(
                CONST_GITHUB_APP_PRIVATE_KEY_ENV,
                KeyringSource.for_credential("service.github_app.private_key", multi_line=True),
            ),
            SecretEntry(
                "DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET",
                KeyringSource.for_credential("service.github_app.webhook_secret"),
                required=False,
            ),
            SecretEntry(
                "DEVOPS_CLI_FIRECRAWL_API_KEY",
                KeyringSource.for_credential("firecrawl.api_key"),
                required=False,
            ),
            # `valkey.password` of the pods: the password of the cache Valkey that the ConfigMap's
            # `valkey.url` names, plus each role password adopted from `llm/valkey-devops-auth` (#6600).
            SecretEntry(
                "DEVOPS_CLI_VALKEY_PASSWORD",
                _DEVOPS_CACHE_VALKEY_AUTH,
                generator=_DEVOPS_CACHE_VALKEY_GENERATOR,
                adopt_from=SecretKeyRef("llm", "valkey-devops-auth", "password"),
            ),
            SecretEntry(
                "VALKEY_SWEEP_PASSWORD",
                _DEVOPS_CACHE_VALKEY_SWEEP,
                generator=_DEVOPS_CACHE_VALKEY_GENERATOR,
                adopt_from=SecretKeyRef("llm", "valkey-devops-auth", "sweep"),
            ),
            SecretEntry(
                "VALKEY_BRAIN_PASSWORD",
                _DEVOPS_CACHE_VALKEY_BRAIN,
                generator=_DEVOPS_CACHE_VALKEY_GENERATOR,
                adopt_from=SecretKeyRef("llm", "valkey-devops-auth", "brain"),
            ),
            SecretEntry(
                "VALKEY_AGENT_PASSWORD",
                _DEVOPS_CACHE_VALKEY_AGENT,
                generator=_DEVOPS_CACHE_VALKEY_GENERATOR,
                adopt_from=SecretKeyRef("llm", "valkey-devops-auth", "agent"),
            ),
            # The stage and implement jobs send the token of Secret devops/mcp-server to the role
            # endpoints of the MCP server.
            SecretEntry(
                "DEVOPS_CLI_MCP_STAGE_TOKEN",
                _MCP_TOKEN,
                required=False,
                adopt_from=SecretKeyRef("devops", "mcp-server", MCP_SERVER_ENV_NAME),
            ),
            SecretEntry(
                "DEVOPS_CLI_MCP_IMPLEMENT_TOKEN",
                _MCP_TOKEN,
                required=False,
                adopt_from=SecretKeyRef("devops", "mcp-server", MCP_SERVER_ENV_NAME),
            ),
            # A pod that loads this Secret with envFrom, such as a Job of CronJob devops-cli,
            # reads Qdrant with the read-only key, so it holds no write or delete path (#3823).
            # The runner pod and the roadmap Service do not hold the key (#6518).
            SecretEntry(
                "DEVOPS_CLI_QDRANT_API_KEY",
                KeyringSource.for_credential("qdrant.read_only_api_key"),
                generator=SecretGenerator("urlsafe", 32),
                adopt_from=SecretKeyRef("llm", "qdrant-api-key", "read-only-api-key"),
            ),
            # Named read-only bearer tokens for the roadmap Service API (#4586, ADR 0029). No pod
            # reads the three input keys directly; `DEVOPS_CLI_SERVICE_API_TOKENS` derives the JSON
            # object read by Deployment `roadmap-service`.
            SecretEntry(
                "ROADMAP_API_TOKEN_GRAFANA",
                KeyringSource(ROADMAP_API_GRAFANA_AUTH_KEY),
                generator=SecretGenerator("urlsafe", 32),
            ),
            SecretEntry(
                "ROADMAP_API_TOKEN_STARTPAGE",
                KeyringSource(ROADMAP_API_STARTPAGE_AUTH_KEY),
                generator=SecretGenerator("urlsafe", 32),
            ),
            SecretEntry(
                "ROADMAP_API_TOKEN_CLI",
                _ROADMAP_API_CLI_TOKEN,
                generator=SecretGenerator("urlsafe", 32),
            ),
            SecretEntry(
                "DEVOPS_CLI_SERVICE_API_TOKENS",
                DerivedSource(
                    '{{"grafana":"{grafana}","startpage":"{startpage}","cli":"{cli}"}}',
                    inputs={
                        "grafana": KeyringSource(ROADMAP_API_GRAFANA_AUTH_KEY),
                        "startpage": KeyringSource(ROADMAP_API_STARTPAGE_AUTH_KEY),
                        "cli": _ROADMAP_API_CLI_TOKEN,
                    },
                ),
            ),
        ),
        restarts=(Workload("deployment", "roadmap-service"),),
        labels={"app.kubernetes.io/name": "devops-cli"},
    ),
    # Secret `devops/roadmap-service-llm-key` (key `api-key`) is owned by External Secrets
    # (`externalsecrets.external-secrets.io/roadmap-service-llm-key`), not `push-secrets` (#9841).
    ClusterSecret(
        namespace="devops",
        name="qdrant-api-key",
        stack="devops",
        entries=(
            SecretEntry(
                "api-key",
                KeyringSource.for_credential("qdrant.api_key"),
                generator=SecretGenerator("urlsafe", 32),
                adopt_from=SecretKeyRef("llm", "qdrant-api-key", "api-key"),
            ),
        ),
        labels={"app.kubernetes.io/name": "rag-ingest"},
    ),
    # A collection-scoped HS256 JWT signed with the Qdrant admin key giving the roadmap Service
    # read-write access to `devops_research` only, with no manage permission (#4015, ADR 0066).
    ClusterSecret(
        namespace="devops",
        name="qdrant-research-token",
        stack="devops",
        entries=(
            SecretEntry(
                "api-key",
                QdrantJwtSource(
                    signing_key=KeyringSource.for_credential("qdrant.api_key"),
                    collection=DEFAULT_RAG_RESEARCH_COLLECTION,
                    access="rw",
                ),
            ),
        ),
        restarts=(Workload("deployment", "roadmap-service"),),
        labels={"app.kubernetes.io/name": "roadmap-service"},
    ),
    ClusterSecret(
        namespace="devops",
        name="openrouter-activity",
        stack="devops",
        entries=(
            SecretEntry(
                "DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY",
                KeyringSource.for_credential("openrouter.management_key"),
                required=False,
            ),
        ),
        labels={"app.kubernetes.io/name": "openrouter-reconcile"},
    ),
    # The read-only Gitea token of the pods of WorkflowTemplate `branch-gate` (#9756). The prep
    # pod reads it from key `token` with `secretKeyRef` and clones the commit under test. A
    # person makes the Gitea user and its token once (k8s/README.md, Branch Gate), and stores the
    # token with `devops config set gitea.gate_token --from-file -`. Each Workflow pod reads the
    # Secret at its start, so no workload restarts. A push with no token skips it.
    ClusterSecret(
        namespace="devops",
        name="branch-gate-gitea",
        stack="devops",
        entries=(
            SecretEntry(
                "token",
                KeyringSource.for_credential("gitea.gate_token"),
                required=False,
            ),
        ),
        labels={"app.kubernetes.io/name": "branch-gate"},
    ),
)

# The Secrets that serve an optional feature: a workload starts without one, and only that
# feature is unavailable. A pull request that adds a reference to one of these makes the reference
# optional, so a missing Secret never stops a required Service (#5200).
OPTIONAL_FEATURE_SECRETS: Final[tuple[str, ...]] = (
    "monitoring/grafana-image-renderer",
    "devops/renovate",
    "research/searxng-metrics-auth",
    "devops/qdrant-research-token",
    "devops/openrouter-activity",
    "devops/branch-gate-gitea",
)


def secret_names(table: Iterable[ClusterSecret] | None = None) -> list[str]:
    """Every `namespace/name` in the table, in its order."""
    if table is None:
        table = load_cluster_secrets_table()
    return [secret.ref for secret in table]


def secrets_for_stacks(
    stacks: Iterable[str], table: Iterable[ClusterSecret] | None = None
) -> tuple[ClusterSecret, ...]:
    """The rows of the given stacks, in table order."""
    if table is None:
        table = load_cluster_secrets_table()
    wanted = set(stacks)
    return tuple(secret for secret in table if secret.stack in wanted)


def secrets_by_ref(
    refs: Iterable[str], table: Iterable[ClusterSecret] | None = None
) -> tuple[tuple[ClusterSecret, ...], list[str]]:
    """The rows named `namespace/name`, in table order, and the names the table lacks."""
    if table is None:
        table = load_cluster_secrets_table()
    wanted = list(dict.fromkeys(refs))
    rows = tuple(table)
    known = {secret.ref for secret in rows}
    return tuple(secret for secret in rows if secret.ref in wanted), [
        ref for ref in wanted if ref not in known
    ]


def table_stacks(table: Iterable[ClusterSecret] | None = None) -> tuple[str, ...]:
    """The stacks the table's rows belong to, in table order."""
    if table is None:
        table = load_cluster_secrets_table()
    return tuple(dict.fromkeys(secret.stack for secret in table))


def keyring_sources(entry: SecretEntry) -> tuple[KeyringSource, ...]:
    """The keyring entries an entry reads: its own source, or the inputs of a derived one."""
    source = entry.source
    sources = (
        source.inputs.values()
        if isinstance(source, (DerivedSource, QdrantJwtSource))
        else (source,)
    )
    return tuple(s for s in sources if isinstance(s, KeyringSource))


def generator_for_option(
    option: str, table: Iterable[ClusterSecret] | None = None
) -> SecretGenerator | None:
    """The generator the table declares for the managed credential `option`."""
    if table is None:
        table = load_cluster_secrets_table()
    return next(
        (
            entry.generator
            for secret in table
            for entry in secret.entries
            if entry.generator is not None
            and any(source.option == option for source in keyring_sources(entry))
        ),
        None,
    )


def generator_for_keyring_key(
    keyring_key: str, table: Iterable[ClusterSecret] | None = None
) -> SecretGenerator | None:
    """The generator the table declares for keyring-only entry `keyring_key` (#8314)."""
    if table is None:
        table = load_cluster_secrets_table()
    return next(
        (
            entry.generator
            for secret in table
            for entry in secret.entries
            if entry.generator is not None
            and any(
                source.key == keyring_key and source.option is None
                for source in keyring_sources(entry)
            )
        ),
        None,
    )


def generator_option_names(
    table: Iterable[ClusterSecret] | None = None,
) -> tuple[str, ...]:
    """The managed credential options whose row declares a generator, sorted."""
    if table is None:
        table = load_cluster_secrets_table()
    return tuple(
        sorted(
            {
                source.option
                for secret in table
                for entry in secret.entries
                if entry.generator is not None
                for source in keyring_sources(entry)
                if source.option is not None
            }
        )
    )


def keyring_only_keys(table: Iterable[ClusterSecret] | None = None) -> frozenset[str]:
    """The keyring keys the table declares that no Settings option reads."""
    if table is None:
        table = load_cluster_secrets_table()
    return frozenset(
        source.key
        for secret in table
        for entry in secret.entries
        for source in keyring_sources(entry)
        if source.option is None
    )


def _resolve_manifest_namespace(doc: Any, file_path: Path, root: Path) -> str:
    """Find the namespace of a document from its metadata, or from its path under k8s."""
    if isinstance(doc, dict):
        meta = doc.get("metadata")
        if isinstance(meta, dict):
            ns = meta.get("namespace")
            if isinstance(ns, str) and ns:
                return ns
    if root.is_dir() and file_path.is_relative_to(root):
        rel = file_path.relative_to(root)
        if len(rel.parts) > 1:
            return rel.parts[0]
    return file_path.parent.name


def _find_secret_key_refs(node: Any) -> list[tuple[str, str]]:
    """Return each (secret_name, key_name) referenced by a secretKeyRef in node."""
    refs: list[tuple[str, str]] = []
    stack = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, dict):
            skr = current.get("secretKeyRef")
            if isinstance(skr, dict):
                name = skr.get("name")
                key = skr.get("key")
                if isinstance(name, str) and isinstance(key, str):
                    refs.append((name, key))
            stack.extend(current.values())
        elif isinstance(current, list):
            stack.extend(current)
    return refs


def _check_secret_ref(
    secret_name: str,
    key: str,
    doc_ns: str,
    table_by_ref: Mapping[str, ClusterSecret],
    table_by_name: Mapping[str, list[ClusterSecret]],
    file_path: Path,
) -> str | None:
    secret_ref = f"{doc_ns}/{secret_name}" if doc_ns else None
    matched_secret: ClusterSecret | None = None
    if secret_ref and secret_ref in table_by_ref:
        matched_secret = table_by_ref[secret_ref]
    elif not secret_ref and len(table_by_name.get(secret_name, ())) == 1:
        matched_secret = table_by_name[secret_name][0]

    if matched_secret is None:
        return None

    known_keys = {entry.key for entry in matched_secret.entries}
    if key not in known_keys:
        return f"{file_path}: Secret {matched_secret.ref} has no row for key {key!r}"
    return None


def check_secret_key_refs(
    k8s_dir: Path | str,
    table: Iterable[ClusterSecret] | None = None,
) -> list[str]:
    """Verify that every secretKeyRef in manifests or values under `k8s_dir` referencing a Secret
    in `table` names a key of that Secret's entries.

    Returns a list of findings for any unknown key referenced. Skips Secrets that are not in
    `table` (such as chart-made or operator-made Secrets).
    """
    root = Path(k8s_dir)
    if table is None:
        table = load_cluster_secrets_table()
    table_list = tuple(table)
    table_by_ref = {s.ref: s for s in table_list}
    table_by_name: dict[str, list[ClusterSecret]] = {}
    for s in table_list:
        table_by_name.setdefault(s.name, []).append(s)

    files = (
        [root]
        if root.is_file()
        else [p for p in sorted(root.rglob("*")) if p.is_file() and p.suffix in (".yaml", ".yml")]
    )
    findings: list[str] = []
    for file_path in files:
        content = file_path.read_text(encoding="utf-8")
        documents = list(yaml.safe_load_all(content))

        for doc in documents:
            if not isinstance(doc, (dict, list)):
                continue
            doc_ns = _resolve_manifest_namespace(doc, file_path, root)
            for secret_name, key in _find_secret_key_refs(doc):
                problem = _check_secret_ref(
                    secret_name, key, doc_ns, table_by_ref, table_by_name, file_path
                )
                if problem:
                    findings.append(problem)
    return findings
