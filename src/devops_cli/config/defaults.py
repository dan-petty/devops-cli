"""Configuration defaults and consolidated high timeout values."""

from __future__ import annotations

import ipaddress
import sys
from ipaddress import IPv4Address, IPv6Address
from pathlib import Path
from typing import Final, Literal

from devops_cli.config.constants import (
    CONST_ANALYSIS_DIR_NAME,
    CONST_AUDIT_LOG_NAME,
    CONST_BENCHMARKS_DIR_NAME,
    CONST_CACHE_DIR_NAME,
    CONST_CONFIG_DIR,
    CONST_DOCS_DIR_PATH,
    CONST_FEEDBACK_DATASET_NAME,
    CONST_LOGS_DIR_NAME,
    CONST_MODELS_DIR_NAME,
    CONST_RAG_DIR_NAME,
    CONST_RENOVATE_GITHUB_APP_SLUG,
    CONST_REVIEWS_DIR_NAME,
    CONST_RUNS_DIR_NAME,
    CONST_SAMPLES_DIR_NAME,
    CONST_TLS_DIR_NAME,
)


def default_python_image() -> str:
    """The slim image of the Python minor of the running interpreter."""
    return f"python:{sys.version_info.major}.{sys.version_info.minor}-slim"


# The image of a Python container that a command starts when the caller names none. A command
# option takes no literal default, so the generated documents and the MCP tool listing hold no
# Python version.
DEFAULT_PYTHON_IMAGE: str = default_python_image()

# ── Data Directories & Artifact Default Paths ─────────────────────────────────
DEFAULT_DATA_DIR = Path(".data")
DEFAULT_ANALYSIS_DATA_DIR = DEFAULT_DATA_DIR / CONST_ANALYSIS_DIR_NAME
DEFAULT_MAX_CACHED_ANALYSES: int = 15
DEFAULT_REVIEWS_DATA_DIR = DEFAULT_DATA_DIR / CONST_REVIEWS_DIR_NAME
DEFAULT_LOGS_DATA_DIR = DEFAULT_DATA_DIR / CONST_LOGS_DIR_NAME
DEFAULT_MODELS_DATA_DIR = DEFAULT_DATA_DIR / CONST_MODELS_DIR_NAME
DEFAULT_CACHE_DATA_DIR = DEFAULT_DATA_DIR / CONST_CACHE_DIR_NAME
DEFAULT_BENCHMARKS_DATA_DIR = DEFAULT_DATA_DIR / CONST_BENCHMARKS_DIR_NAME
DEFAULT_AUDIT_LOG_PATH = DEFAULT_LOGS_DATA_DIR / CONST_AUDIT_LOG_NAME
DEFAULT_FEEDBACK_DATASET_PATH = DEFAULT_DATA_DIR / CONST_FEEDBACK_DATASET_NAME
DEFAULT_TLS_DATA_DIR = DEFAULT_DATA_DIR / CONST_TLS_DIR_NAME
DEFAULT_RAG_DATA_DIR = DEFAULT_DATA_DIR / CONST_RAG_DIR_NAME
DEFAULT_SAMPLES_DATA_DIR = DEFAULT_DATA_DIR / CONST_SAMPLES_DIR_NAME
DEFAULT_RUNS_DATA_DIR = DEFAULT_DATA_DIR / CONST_RUNS_DIR_NAME
DEFAULT_SANDBOX_DATA_DIR = DEFAULT_DATA_DIR / "sandbox"
DEFAULT_SANDBOX_INSTANCES_FILE = DEFAULT_SANDBOX_DATA_DIR / "instances.json"
DEFAULT_SANDBOX_INCIDENTS_DIR = DEFAULT_SANDBOX_DATA_DIR / "incidents"
DEFAULT_SANDBOX_EXCLUDE_HOME: bool = True
DEFAULT_SANDBOX_NAMESPACE: str = "sandbox"

# ── General Defaults ──────────────────────────────────────────────────────────
DEFAULT_SSH_KEY_DIR = Path.home() / ".ssh"
DEFAULT_SSH_KEY_PREFIX: str | None = None
DEFAULT_SSH_ROTATION_DAYS = 90
DEFAULT_REPOS_BASE_DIR = Path("repos")
# `devops infra` (#5120): the age after which a plan is refused, the bounds of a drain and of the
# wait for a node to be Ready, and the `devops ssh` prefix of the key that Ansible connects with.
DEFAULT_INFRA_PLAN_MAX_AGE_HOURS: int = 24
DEFAULT_INFRA_DRAIN_TIMEOUT_SECONDS: int = 180
DEFAULT_INFRA_NODE_READY_TIMEOUT_SECONDS: int = 900
DEFAULT_INFRA_SSH_KEY_PREFIX: str = "ansible"
# The bound of each local Ansible read of `devops infra onboard`: the config dump, the inventory.
DEFAULT_INFRA_ANSIBLE_READ_TIMEOUT_SECONDS: float = 120.0
# The bound of each git command of the read of an infra repo at its default branch (#5162): the
# fetch of origin and the export of the commit.
DEFAULT_INFRA_GIT_TIMEOUT_SECONDS: float = 300.0
# The bound of the SSH check of `devops infra status --ping` (#5123): one ansible-runner run on the
# hosts in service, each with a connection bound of 10 s.
DEFAULT_INFRA_PING_TIMEOUT_SECONDS: float = 300.0
# The bounds of `devops infra plan` (#5124): the install of the pinned collections of the repo, and
# the check-mode run. ansible-runner stops the run at its own bound (`job_timeout`), which is the
# margin below the process bound, so the run ends with its artifacts and a status of `timeout`.
DEFAULT_INFRA_GALAXY_TIMEOUT_SECONDS: float = 600.0
DEFAULT_INFRA_PLAN_TIMEOUT_SECONDS: float = 1800.0
DEFAULT_INFRA_PLAN_TIMEOUT_MARGIN_SECONDS: int = 60
# The node steps of `devops infra apply` (#5125). Each kubectl request stops at its request bound,
# below the process bound of the command. The drain check (`kubectl drain --dry-run=server`) stops
# at its own bound, and a drain at `infra.drain_timeout_seconds`, each the margin below its
# process bound. The waits for Ready and for health read the cluster once each poll interval.
DEFAULT_INFRA_KUBECTL_REQUEST_TIMEOUT_SECONDS: int = 30
DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS: float = 60.0
DEFAULT_INFRA_DRAIN_CHECK_TIMEOUT_SECONDS: int = 30
DEFAULT_INFRA_DRAIN_MARGIN_SECONDS: int = 60
DEFAULT_INFRA_NODE_POLL_SECONDS: float = 10.0
# The ad-hoc tasks of `devops infra node restart` and `reboot` (#5128): the bound of the unit
# restart (`ansible --task-timeout`) and of the wait of `ansible.builtin.reboot` for the host to
# answer again (`reboot_timeout`). The process bound of each is its bound and the margin, so Ansible
# stops first and writes its result.
DEFAULT_INFRA_NODE_RESTART_TIMEOUT_SECONDS: int = 300
DEFAULT_INFRA_REBOOT_TIMEOUT_SECONDS: int = 600
DEFAULT_INFRA_NODE_TASK_MARGIN_SECONDS: int = 120
DEFAULT_DOCS_DIR = CONST_DOCS_DIR_PATH
DEFAULT_WORKSPACE_FILE = Path(".code-workspace")
DEFAULT_AI_PROVIDER = "ollama"
# A model that the gateway config sends to the tier of the default Ollama Service, and a gateway
# group of the same name, so `provider: ollama` and `provider: gateway` both find it. It is the
# model of the devops-chat route and of config.example.yaml.
DEFAULT_AI_MODEL = "qwen3.8:27b"
DEFAULT_AI_FALLBACK_PROVIDER = "ollama"
# A model that the gateway config sends to the tier of the default Ollama Service, the model of
# the devops-coder route.
DEFAULT_AI_FALLBACK_MODEL = "qwen3.8:27b"
# The hosted model that local chat tokens are priced against when `ai.reference_model` is not
# set (#2194). The Service ConfigMap template sets `qwen3.8:27b` and its price (#4241), and the AI
# spend dashboard holds that price (#5914). Change both together.
DEFAULT_AI_REFERENCE_MODEL: str = "gpt-4o"
# The hosted model that local embedding tokens are priced against, and the genai-prices provider
# that prices both reference models: genai-prices finds no provider for an embedding model by its
# name alone (#1623).
DEFAULT_AI_REFERENCE_EMBEDDING_MODEL: str = "text-embedding-3-small"
DEFAULT_AI_REFERENCE_PROVIDER: str = "openai"
DEFAULT_AI_HARDWARE_COST_USD: float = 0.0
DEFAULT_AI_REASONING_EFFORT: str | None = None
DEFAULT_AI_SUPPORTS_REASONING: Final[bool] = False
DEFAULT_THINKING_MAX_THOUGHT_CHARS: Final[int] = 65_536
DEFAULT_THINKING_INITIAL_STATE: Final[str] = "emitting"
DEFAULT_THINKING_TAGS: Final[tuple[str, str]] = ("<think>", "</think>")
DEFAULT_AI_TEMPERATURE: float = 0.1
DEFAULT_AI_TOP_P: float = 0.95
DEFAULT_AI_CONTEXT_WINDOW: int = 32768
# The gateway group that serves one step of `devops roadmap implement` (#2664): qwen3.8:27b on a
# tier whose context length is 262144 tokens. A step builds its inputs to fit 128000 of them, the
# budget that a step was measured with; the tier holds more, and a longer window is a separate
# measurement.
DEFAULT_AI_IMPLEMENT_MODEL: str = "devops-coder"
DEFAULT_AI_IMPLEMENT_CONTEXT_WINDOW: int = 128000
# The model and the window of the task `review` of `devops roadmap step review` (#5969). A new job
# starts on DeepSeek through the gateway (owner rule of 2026-11-16) until its grade holds 80%. The
# window is the smallest that an fp8 provider of that gateway group offers. The ConfigMap of a
# release before this task cannot hold the key, so the code holds the model.
DEFAULT_AI_REVIEW_MODEL: str = "openrouter/deepseek/deepseek-v4.1-flash-1017"
DEFAULT_AI_REVIEW_CONTEXT_WINDOW: int = 256000
DEFAULT_OLLAMA_MAX_PARALLEL: int = 2
DEFAULT_OLLAMA_SLOT_TIMEOUT_SECONDS: float = 900.0
DEFAULT_OLLAMA_SLOT_POLL_INTERVAL_SECONDS: float = 2.0
DEFAULT_AI_MAX_RESPONSE_BYTES: int = 50 * 1024 * 1024  # 50 MiB limit
# The most one streamed event, or one unterminated stream line, may hold before the stream is
# refused: httpx2's DEFAULT_MAX_EVENT_SIZE_BYTES. MAX_STREAM_BYTES still bounds the whole stream.
DEFAULT_AI_STREAM_MAX_EVENT_BYTES: int = 1024 * 1024
DEFAULT_AI_PREWARM_KEEP_ALIVE: str = "1h"
DEFAULT_AI_EVICT_KEEP_ALIVE: int = 0
DEFAULT_AI_MAX_RETRIES: int = 4
# Maximum seconds a streamed gateway call waits for its first content event before ending and
# retrying via `FallbackModel` (#6000). Sits below the gateway router timeout (900 s) and
# `ai.request_timeout_seconds` (1200 s).
DEFAULT_AI_FIRST_TOKEN_TIMEOUT_SECONDS: int = 60
# The one deadline of a pydantic-ai call to a gateway chat group: every send of the call and the
# read of its stream (#5965). It is above the router timeout of the gateway config (900 s,
# llm/gateway/config.yaml of the environment tree) and each deployment timeout there, so the
# gateway ends a stuck attempt first and can retry it or fall back. It is below the margin of a
# stage Job (1800 s) and the deadline of a runner Job (7200 s). No test reads the router timeout:
# the live check of spec ai-gateway-routing ("The timeouts nest") holds this order.
DEFAULT_AI_REQUEST_TIMEOUT_SECONDS: int = 1200
DEFAULT_AI_GATEWAY_PROVIDER: str = "litellm"
DEFAULT_AI_GATEWAY_URL: str = "http://localhost:4000/v1"
# The default Ollama Service (llm/profiles/services.yaml of the environment tree): the fast tier's
# speed Service. It names no VRAM size, so a host change moves its selector and not this name
# (#1637).
DEFAULT_OLLAMA_CLUSTER_SERVICE: str = "ollama-fast"
DEFAULT_OLLAMA_CLUSTER_URL: str = (
    f"http://{DEFAULT_OLLAMA_CLUSTER_SERVICE}.llm.svc.cluster.local:11434"
)
# The Service of an Ollama instance that serves embedding models. The default Service above names
# a tier that loads one chat model and no embedding model (#3567). The Service name comes from
# the GPU thresholds (llm/profiles/gpu-thresholds.yaml of the environment tree).
DEFAULT_OLLAMA_EMBEDDING_CLUSTER_SERVICE: str = "ollama-24gib-embed-gpu0"
DEFAULT_OLLAMA_EMBEDDING_CLUSTER_URL: str = (
    f"http://{DEFAULT_OLLAMA_EMBEDDING_CLUSTER_SERVICE}.llm.svc.cluster.local:11434"
)
DEFAULT_AI_GATEWAY_ENABLED: bool = False
DEFAULT_AI_GATEWAY_HEALTH_TIMEOUT_SECONDS: float = 5.0
# `devops ai gateway tune`: the sweep runs in an ephemeral container attached to the gateway pod,
# since the inference backends admit traffic only from the gateway. Its image is
# `DEFAULT_PYTHON_IMAGE`.
DEFAULT_AI_GATEWAY_SERVICE: str = "llm-gateway"
DEFAULT_AI_GATEWAY_DEPLOYMENT: str = "llm-gateway"
DEFAULT_GATEWAY_TUNE_MODEL_GROUP: str = "devops-review"
DEFAULT_GATEWAY_TUNE_CONCURRENCY: str = "1,4,8"
DEFAULT_GATEWAY_TUNE_ROUNDS: int = 2
DEFAULT_GATEWAY_TUNE_PROMPT_TOKENS: int = 512
# `devops ai gateway load` looks back this far unless told otherwise.
DEFAULT_POOL_LOAD_WINDOW = "1h"
# Reply length for the capacity pass, and the cap on natural replies in the cost pass.
DEFAULT_GATEWAY_TUNE_MAX_TOKENS: int = 200
DEFAULT_GATEWAY_TUNE_REQUEST_TIMEOUT_SECONDS: float = 300.0
DEFAULT_STRUCTURED_OUTPUT_MAX_RETRIES: int = 2
DEFAULT_STRUCTURED_RETRY_BACKOFF_SECONDS: float = 0.5
DEFAULT_LLM_CACHE_ENABLED: bool = True
DEFAULT_LLM_CACHE_TTL_SECONDS: int = 86400 * 7  # 7 days
DEFAULT_LLM_CACHE_MAX_ENTRIES: int = 1000
DEFAULT_PR_STATE = "open"
DEFAULT_MAX_CONTEXT_TOKENS: int = 32768
DEFAULT_DIFF_CHUNK_BUDGET: int = 32768
DEFAULT_SEMGREP_CONFIG: str = "p/default"

# ── Benchmark Defaults ────────────────────────────────────────────────────────
DEFAULT_BENCHMARK_CONCURRENCY: int = 4
DEFAULT_BENCHMARK_FORMAT: str = "table"
DEFAULT_BENCHMARK_SAMPLES: int = 5
DEFAULT_BENCHMARK_TYPE: str = "auto"
DEFAULT_EMBEDDING_BENCHMARK_MODELS: tuple[str, ...] = ("bge-m3:latest", "qwen3-embedding:0.6b")
DEFAULT_EMBEDDING_BENCHMARK_CONCURRENCY: int = 4
DEFAULT_EMBEDDING_BENCHMARK_SAMPLE_COUNT: int = 15

# Embedding Benchmark Dry-Run Simulation Defaults
DEFAULT_DRY_RUN_EMBEDDING_DIMENSION: int = 768
DEFAULT_DRY_RUN_EMBEDDING_RECALL: float = 100.0
DEFAULT_DRY_RUN_EMBEDDING_MRR: float = 1.0
DEFAULT_DRY_RUN_EMBEDDING_NDCG: float = 1.0
DEFAULT_DRY_RUN_EMBEDDING_MARGIN: float = 0.45
DEFAULT_DRY_RUN_EMBEDDING_SEPARATION: float = 0.48
DEFAULT_DRY_RUN_EMBEDDING_LATENCY_P50: float = 12.5
DEFAULT_DRY_RUN_EMBEDDING_LATENCY_P95: float = 18.2
DEFAULT_DRY_RUN_EMBEDDING_THROUGHPUT_ITEMS: float = 85.0
DEFAULT_DRY_RUN_EMBEDDING_THROUGHPUT_CHARS: float = 18500.0
DEFAULT_DRY_RUN_EMBEDDING_OVERALL_SCORE: float = 95.0
DEFAULT_DRY_RUN_EMBEDDING_CATEGORIES: tuple[str, ...] = (
    "security",
    "kubernetes",
    "architecture",
    "ci_cd",
    "infrastructure",
)

# ── TLS & Cryptographic Defaults ──────────────────────────────────────────────
DEFAULT_TLS_DIR = CONST_CONFIG_DIR / CONST_TLS_DIR_NAME
DEFAULT_CA_VALIDITY_DAYS: int = 3650  # 10 years for Root CA
DEFAULT_TLS_VALIDITY_DAYS: int = 365  # 1 year for Server/Client Certs
DEFAULT_TLS_KEY_SIZE: int = 2048
DEFAULT_TLS_ORGANIZATION: str = "Homelab DevOps"
DEFAULT_TLS_COUNTRY: str = "US"
DEFAULT_HOMELAB_DOMAINS: tuple[str, ...] = (
    "*.homelab.local",
    "homelab.local",
    "*.local",
    "localhost",
    "argocd.homelab.local",
    "grafana.homelab.local",
    "prometheus.homelab.local",
    "ollama.homelab.local",
    "open-webui.homelab.local",
    "qdrant.homelab.local",
    "tempo.homelab.local",
    "otel.homelab.local",
)
DEFAULT_HOMELAB_IPS: tuple[IPv4Address | IPv6Address, ...] = (
    ipaddress.ip_address("127.0.0.1"),
    ipaddress.ip_address("::1"),
    ipaddress.ip_address("192.168.49.2"),  # Minikube standard node IP
)

# ── RAG & Vector Store Defaults ───────────────────────────────────────────────
DEFAULT_QDRANT_URL = "http://localhost:6333"
DEFAULT_RAG_COLLECTION = "devops_code"
DEFAULT_RAG_DOCS_COLLECTION = "devops_docs"
DEFAULT_RAG_LIBRARIES_COLLECTION = "devops_libraries"
DEFAULT_RAG_RESEARCH_COLLECTION = "devops_research"
DEFAULT_RESEARCH_EXPIRY_DAYS = 30
DEFAULT_RESEARCH_JUDGE_RECORD_LIMIT: Final[int] = 50
DEFAULT_RESEARCH_JUDGE_DAILY_TOKEN_LIMIT: Final[int] = 500_000
DEFAULT_RESEARCH_MAX_REQUESTS_PER_SWEEP: Final[int] = 50
DEFAULT_RESEARCH_EOL_MAX_RESPONSE_BYTES: Final[int] = 2 * 1024 * 1024
DEFAULT_RENOVATE_REPORT_PATH: Final[str] = ".data/renovate-report.json"
DEFAULT_VALKEY_SYMBOL_TTL_SECONDS = 604800  # 7 days TTL for cached symbol signatures
DEFAULT_RAG_EMBEDDING_MODEL = "qwen3-embedding:0.6b"
# The models of `devops ai bundle-models`: the models that the default chat and embedding tasks
# call, so an air-gapped devcontainer holds the models that the defaults name.
DEFAULT_BUNDLE_MODELS: tuple[str, ...] = (DEFAULT_AI_MODEL, DEFAULT_RAG_EMBEDDING_MODEL)
# Max entries in the memory cache of embeddings. One intake run embeds about 1,800 texts (#4447).
DEFAULT_RAG_EMBEDDING_CACHE_SIZE: int = 2048
# The disk cache of embeddings under the data directory, which keeps the vectors of intake
# between two CLI runs. A write removes each vector that no run used for 30 days (#4447).
DEFAULT_RAG_EMBEDDING_DISK_CACHE_FILENAME: str = "embeddings.db"
DEFAULT_RAG_EMBEDDING_DISK_CACHE_IDLE_SECONDS: int = 30 * 86400
DEFAULT_RAG_EMBEDDING_TIMEOUT: float = 15.0  # Read timeout of one direct Ollama node, then failover
# Read timeout of one embedding batch sent to the gateway or to an OpenAI-compatible API. On
# 2026-10-23, the slowest batch that a gateway tier answered took 76 s, and a 30 s read timeout
# stopped 70 batches at 29 to 30 s. 120 s is more than 1.5 times the slowest reply (#2011).
DEFAULT_RAG_EMBEDDING_BATCH_TIMEOUT: float = 120.0
DEFAULT_RAG_EMBEDDING_BATCH_SIZE: int = 32  # Dynamic batch starting size
DEFAULT_RAG_EMBEDDING_MIN_BATCH_SIZE: int = 1  # Smallest batch: one text, whose failure raises
DEFAULT_RAG_EMBEDDING_LATENCY_THRESHOLD_SECONDS: float = 2.0  # Target latency ceiling
# A batch counts toward an increase of the batch size only when it takes at most this share of
# the latency threshold. One increase step adds 2 texts (CONST_AIMD_ADDITIVE_INCREASE_STEP), so
# for a size of 2 texts or more, the new size is not more than two times the old size. When the
# latency of a batch increases at most linearly with its size, a size whose batch takes half of
# the threshold or less can become two times as large and stay at or below the threshold.
DEFAULT_RAG_EMBEDDING_INCREASE_LATENCY_RATIO: float = 0.5
# After each change of the batch size, a fast batch counts toward an increase only after this
# time. A direct Ollama node gives its reply or its read timeout for a request in the default
# read timeout of a node (DEFAULT_RAG_EMBEDDING_TIMEOUT) or less. Thus no request that was sent
# before the change counts toward the next increase.
DEFAULT_RAG_EMBEDDING_INCREASE_COOLDOWN_SECONDS: float = DEFAULT_RAG_EMBEDDING_TIMEOUT
DEFAULT_RAG_EMBEDDING_BACKOFF_BASE_SECONDS: float = 0.5  # Base delay for exponential backoff
DEFAULT_RAG_EMBEDDING_MAX_BACKOFF_SECONDS: float = 2.0  # Max delay cap for backoff
DEFAULT_VALKEY_EMBEDDING_TTL_SECONDS: int = 604800  # 7 days TTL for cached chunk embeddings
DEFAULT_RAG_TOP_K: int = 5
DEFAULT_RAG_SCORE_THRESHOLD: float = 0.35
DEFAULT_RAG_CHUNK_SIZE: int = 2400
DEFAULT_RAG_CHUNK_OVERLAP: int = 240
DEFAULT_RAG_CACHE_DIR = DEFAULT_RAG_DATA_DIR

# ── Tracing & Telemetry Defaults ──────────────────────────────────────────────
DEFAULT_TEMPO_URL = "http://localhost:3200"
DEFAULT_OTEL_ENDPOINT = "http://localhost:4318"
DEFAULT_PYROSCOPE_URL = "http://localhost:4040"

# ── Tool & Agent Defaults ─────────────────────────────────────────────────────
DEFAULT_TOOL_READ_MAX_BYTES: int = 4000
DEFAULT_TOOL_MAX_BYTES_LIMIT: int = 50 * 1024 * 1024  # 50 MiB limit
DEFAULT_TOOL_DIFF_MAX_CHARS: int = 4000
DEFAULT_TOOL_MAX_FILES: int = 100
DEFAULT_TOOL_MAX_SEARCH_MATCHES: int = 50
DEFAULT_TOOL_BUFFER_CHUNK_SIZE: int = 65536
DEFAULT_AGENT_MAX_TURNS: int = 10
DEFAULT_MCP_SERVER_PORT: int = 8000
DEFAULT_MCP_TRANSPORT = "stdio"
DEFAULT_MCP_HOST = "127.0.0.1"

# ── Security Scanner & Scan Command Defaults ──────────────────────────────────
DEFAULT_TRIVY_SEVERITIES = "UNKNOWN,LOW,MEDIUM,HIGH,CRITICAL"
DEFAULT_TRIVY_SCAN_TYPE = "fs"
DEFAULT_VULNERABILITY_LOOKUP_TIMEOUT_SECONDS: float = 10.0
# Bytes of one OSV answer that the client reads. A larger answer is refused. The largest record of
# api.osv.dev that we read on 2026-11-07 was under 0.5 MiB, and a batch answer holds ids only.
DEFAULT_OSV_MAX_RESPONSE_BYTES: int = 4 * 1024 * 1024  # 4 MiB
# The most queries that `POST /v1/querybatch` takes (https://google.github.io/osv.dev/post-v1-querybatch/).
DEFAULT_OSV_BATCH_MAX_QUERIES: int = 1000
# The repository that holds the Copier template of a new repository and its settings baseline
# (`devops repos onboard`, ADR 0035), with the reusable workflows that the template calls
# (dan-petty/infra#217).
DEFAULT_GITHUB_TEMPLATE_REPOSITORY: str = "dan-petty/github-workflows"
# Bytes of one reply of api.github.com/advisories that the client reads. A page of 100 advisories
# held about 0.2 MiB on 2026-11-07. A larger reply is refused.
DEFAULT_GITHUB_ADVISORIES_MAX_RESPONSE_BYTES: int = 4 * 1024 * 1024  # 4 MiB
# The most package names in the `affects` parameter of one request. The API takes 1000; fewer keep
# the URL short.
DEFAULT_GITHUB_ADVISORIES_AFFECTS_MAX: int = 50
# The most pages that the client reads for one request. A list over this is a failed lookup.
DEFAULT_GITHUB_ADVISORIES_MAX_PAGES: int = 10
# Bytes of the CISA KEV list that the client reads. The list held 1.8 MiB (1769 entries) on
# 2026-11-07, so this leaves room for years of growth.
DEFAULT_KEV_MAX_RESPONSE_BYTES: int = 8 * 1024 * 1024  # 8 MiB
DEFAULT_SECURITY_SCANNER_TIMEOUT_SECONDS: float = 300.0
# A database of osv-scanner or Trivy is 2.6 MB to 220 MB, so a fetch gets longer than a scan (#2131).
DEFAULT_TOOL_DATABASE_FETCH_TIMEOUT_SECONDS: float = 900.0
# The most files one Semgrep run of a review names; each batch has its own timeout, so one that
# runs out of time loses only its files (#1079). Offline with the cached p/default, one run of 300
# files took 81 to 93 s and three batches of 100 took 88 to 94 s in all (#1144): 100 files take
# about 30 s, a tenth of the timeout.
DEFAULT_SEMGREP_REVIEW_BATCH_FILES: int = 100
# The most bytes a registry ruleset download may hold; p/default is 2.5 MB.
DEFAULT_SEMGREP_REGISTRY_MAX_BYTES: int = 32 * 1024 * 1024
DEFAULT_SEMGREP_REGISTRY_TIMEOUT_SECONDS: float = 60.0
# A cached registry ruleset older than this is still used, with a warning that names its age.
DEFAULT_SEMGREP_REGISTRY_TTL_SECONDS: int = 86_400


# ── Telemetry HTTP Defaults ───────────────────────────────────────────────────
DEFAULT_OTEL_HTTP_TIMEOUT_SECONDS: float = 1.0

# ── FastMCP Server Tool Execution Timeouts ─────────────────────────────────────
DEFAULT_MCP_TOOL_TIMEOUT_SECONDS: float = 300.0
DEFAULT_MCP_TOOL_SHORT_TIMEOUT_SECONDS: float = 60.0
DEFAULT_MCP_TOOL_FAST_TIMEOUT_SECONDS: float = 30.0

# ── Docker Defaults ───────────────────────────────────────────────────────────
DEFAULT_DOCKER_TIMEOUT_SECONDS: float = 300.0
DEFAULT_COSIGN_TIMEOUT_SECONDS: float = 60.0

# ── Vault Lease Lifecycle Defaults ───────────────────────────────────────────
# Bound on a single Vault HTTP API call.
DEFAULT_VAULT_REQUEST_TIMEOUT_SECONDS: float = 10.0

# ── Argo GitOps & Progressive Delivery Defaults ──────────────────────────────
# (DEFAULT_ARGOCD_NAMESPACE is defined with the Kubernetes namespace defaults below.)
# Refresh cadence for the live `devops argo rollouts status --watch` view.
DEFAULT_ROLLOUT_WATCH_INTERVAL_SECONDS: float = 2.0
# Poll cadence and wall-clock budget for `devops argo workflows submit --wait`.
DEFAULT_WORKFLOW_POLL_INTERVAL_SECONDS: float = 3.0
DEFAULT_WORKFLOW_WAIT_TIMEOUT_SECONDS: float = 1800.0

# Engine API socket handshake budget. Short by design: the daemon socket is local,
# so a slow ping means the daemon is down rather than merely busy.
DEFAULT_DOCKER_PING_TIMEOUT_SECONDS: float = 2.0
# Reachability and introspection response cache lifetime, mirroring the Kubernetes
# service cache tier so repeated command invocations avoid redundant round-trips.
DEFAULT_DOCKER_CACHE_TTL_SECONDS: float = 5.0
# Lifetime of a remembered failed Engine API answer. Short by design, so a daemon that comes
# back is noticed at the next command rather than after the full cache lifetime.
DEFAULT_DOCKER_FAILURE_CACHE_TTL_SECONDS: float = 2.0
# Grace period granted to a container to flush and exit before SIGKILL.
DEFAULT_DOCKER_STOP_TIMEOUT_SECONDS: int = 10
# ── Connection & Response Timeout Policies ───────────────────────────────────
# NOTE (Design Justification): Connection timeouts are intentionally short (1.0s)
# to fail fast when endpoints are unreachable, while response/read timeouts remain
# high (up to 3600s) to accommodate homelab performance and local AI/LLM inference.
DEFAULT_CONNECT_TIMEOUT_SECONDS: float = 1.0
DEFAULT_AI_CONNECT_TIMEOUT_SECONDS: float = 5.0
# The GitHub session's connect timeout (#983): api.github.com is reached over the public
# internet, where Linux resends a lost SYN after 1, 2 and 4 s and a TLS handshake on a lossy link
# runs longer, so the 1 s bound meant for local services failed live reads. It stays well under
# the 30 s gh's own dialer allows.
DEFAULT_GH_SESSION_CONNECT_TIMEOUT_SECONDS: float = 10.0
# The GitHub session's read timeout (#4626): the longest wait for each chunk of an answer. GitHub
# ends a REST request that it cannot process in 10 s, so a read that waits longer gets no answer.
# The bound is shorter than the call around a GitHub read that the chain test
# `tests/github/test_github_session_timeouts.py` holds: the MCP read of a `resource://gh/`
# resource (`DEFAULT_MCP_TOOL_TIMEOUT_SECONDS`, #4678). So the read fails first and the call around
# it gets its error. Downloads keep `DEFAULT_HTTP_TIMEOUT_SECONDS`.
DEFAULT_GH_SESSION_READ_TIMEOUT_SECONDS: float = 60.0
DEFAULT_POOL_TIMEOUT_SECONDS: float = 1.0
DEFAULT_REVIEW_TIMEOUT_SECONDS: float = 1200.0
DEFAULT_SUBPROCESS_TIMEOUT_SECONDS: float = 1800.0  # 30 minutes (kubectl, helm, minikube, git, gh)
# `devops ci mutate`'s `mutmut run`. The first run mutates the whole source tree (about 196,000
# mutants, 506 s with 8 processes at a load average of 25) and then runs the test suite once,
# serially, for its stats.
DEFAULT_CI_MUTATE_TIMEOUT_SECONDS: float = 14400.0  # 4 hours
DEFAULT_HTTP_TIMEOUT_SECONDS: float = 3600.0  # 1 hour (API requests & downloads)
DEFAULT_HTTP_MAX_REDIRECTS: int = 10  # hops the HTTP broker follows; httpx2 allows 20
DEFAULT_DNS_TIMEOUT_SECONDS: float = 15.0  # 15 seconds (socket DNS resolution)
DEFAULT_STACK_AUTH_TIMEOUT_SECONDS: float = 5.0  # 5 seconds bounded timeout for stack token minting

# ── Server & OpenAPI Defaults ──────────────────────────────────────────────────
DEFAULT_SERVER_TITLE: str = "DevOps CLI REST & OpenAPI Service"
DEFAULT_SERVER_DESCRIPTION: str = (
    "Asynchronous REST API and OpenAPI service engine for workstation automation, "
    "Kubernetes management, AI code reviews, and distributed telemetry."
)
DEFAULT_SERVER_DOCS_URL: str = "/docs"
DEFAULT_SERVER_REDOC_URL: str = "/redoc"
DEFAULT_SERVER_OPENAPI_URL: str = "/openapi.json"
DEFAULT_SERVER_WORKERS: int = 1
DEFAULT_LOG_LEVEL: Final = "info"

# ── Output, Formatting & File Writing Defaults ─────────────────────────────────
DEFAULT_FORMAT_TYPE: str = "json"
DEFAULT_FILE_ENCODING: str = "utf-8"
DEFAULT_JSON_INDENT: int = 2
DEFAULT_SYNTAX_LANGUAGE: str = "text"
DEFAULT_SYNTAX_THEME: str = "ansi_dark"
DEFAULT_PANEL_BORDER_STYLE: str = "cyan"
DEFAULT_TABLE_BORDER_STYLE: str = "dim"
DEFAULT_KEY_STYLE: str = "bold cyan"
DEFAULT_VALUE_STYLE: str = "green"
DEFAULT_PROGRESS_DESC_WORKING: str = "Working..."
DEFAULT_PROGRESS_DESC_PROCESSING: str = "Processing..."
DEFAULT_PROGRESS_TOTAL: float = 100.0
DEFAULT_BADGE_OK_COLOR: str = "green"
DEFAULT_BADGE_FAIL_COLOR: str = "red"
DEFAULT_BADGE_WARN_COLOR: str = "yellow"
DEFAULT_CODE_SPAN_COLOR: str = "cyan"
DEFAULT_STREAM_NAME: Final = "stdout"

# ── AI, RAG & Agent Defaults ──────────────────────────────────────────────────
DEFAULT_TIKTOKEN_MODEL: str = "gpt-4o"
DEFAULT_TIKTOKEN_CACHE_ENV_VARS: tuple[str, ...] = ("TIKTOKEN_CACHE_DIR", "DATA_GYM_CACHE_DIR")
DEFAULT_TIKTOKEN_FALLBACK_CACHE_DIRS: tuple[str, ...] = (
    "/app/.cache/tiktoken",
    "/usr/local/share/tiktoken",
)
DEFAULT_TRUNCATION_SUFFIX: str = "\n...[truncated due to context budget]"
DEFAULT_RAG_MAX_CHARS: int = 32000
DEFAULT_RAG_INVESTIGATION_MAX_CHARS: int = 24000
DEFAULT_RAG_INVESTIGATION_MAX_QUERY_CHARS: int = 2048  # Longer lookup queries are cut
DEFAULT_RAG_KB_SYNC_FAILURE_COOLDOWN_SECONDS: Final[float] = (
    1800.0  # 30-minute cooldown on KB rebuild failure
)
# `qdrant.timeout`: how long each Qdrant request, a search or an indexing upsert or delete, waits
# per attempt. 60 s is too short for a homelab Qdrant search; 300 to 600 s suits one (#975).
DEFAULT_QDRANT_TIMEOUT_SECONDS: float = 300.0
DEFAULT_QDRANT_DISTANCE: str = "Cosine"
DEFAULT_AI_TEST_PROMPT: str = "Hello, world!"
DEFAULT_MAX_AST_FILE_SIZE_BYTES: int = 50 * 1024 * 1024  # 50MB DoS protection limit
DEFAULT_AI_SPEND_DB_FILENAME: str = "spend.db"
DEFAULT_AI_PRICING_OVERRIDES_FILENAME: str = "pricing_overrides.json"

DEFAULT_MATCH_ALL_PATTERN: str = "*"
DEFAULT_REVIEW_MAX_DIFF_CHARS: int = 128000
# Runs per review benchmark; findings vary between identical runs, so medians need several.
DEFAULT_REVIEW_BENCHMARK_RUNS: int = 3
# Seed for synthetic defect corpora; the same seed and files give the same injections.
DEFAULT_REVIEW_CORPUS_SEED: int = 1
DEFAULT_REVIEW_LINE_OVERLAP_TOLERANCE: int = 2
DEFAULT_REVIEW_TITLE_SIMILARITY_THRESHOLD: float = 0.5
DEFAULT_REVIEW_MAX_TITLE_LENGTH: int = 200
DEFAULT_REVIEW_MAX_SUMMARY_PREVIEW_LENGTH: int = 300
# Recurring defect classes a review's headline names; the Key Bad Patterns section lists them all.
DEFAULT_REVIEW_HEADLINE_THEMES: int = 3
DEFAULT_CRITERIA_EXECUTION_TIMEOUT_SECONDS: Final[float] = 5.0
DEFAULT_CRITERIA_MAX_OUTPUT_BYTES: Final[int] = 4096
DEFAULT_HOST_SANDBOX_BINARY: Final[str] = "/usr/bin/bwrap"
DEFAULT_PRE_ANALYSIS_WORKERS: int = 4
DEFAULT_REVIEW_CONCURRENCY: int = 4
DEFAULT_GATEWAY_REVIEW_SLOTS: dict[str, int] = {
    "http://ollama-48gib-fast.llm.svc.cluster.local:11434": 1,
    "http://ollama-64gib-standard.llm.svc.cluster.local:11434": 1,
}
DEFAULT_GATEWAY_REVIEW_CONCURRENCY: int = sum(DEFAULT_GATEWAY_REVIEW_SLOTS.values())
# The longest a gateway chat request waits for one of those slots, as long as an Ollama lease.
DEFAULT_GATEWAY_SLOT_TIMEOUT_SECONDS: float = 900.0
DEFAULT_REVIEW_MAX_CONCURRENCY: int = 32
DEFAULT_REVIEW_RATE_LIMIT: float = 10.0
DEFAULT_REVIEW_RATE_CAPACITY: float = 10.0
DEFAULT_BANDIT_SEVERITY: str = "medium"
# The niceness `devops ci security` starts Bandit with (#1725). The test row is the full gate's
# critical path, and Bandit beside its workers took 61 s against 21 s alone; niced, it takes the
# CPU they leave idle instead of theirs. 10 rather than 19: the scheduler weighs a niceness of 10
# at about a tenth of 0, and 19 at about a seventieth, so on a host other work keeps busy Bandit
# still finishes. On an idle CPU a niced process runs at full speed.
DEFAULT_CI_BANDIT_NICENESS: Final[int] = 10
# `devops ci test --repeat`: 0 is a single run in file order; ci.yml's pull-request job passes 3.
DEFAULT_CI_TEST_REPEAT_RUNS: Final[int] = 0
# The workers of a narrowed `devops ci test <paths>` run given no `-n` (#1669): serial up to this
# many test modules, then this many workers. The full suite keeps addopts' `-n logical`. Median of
# 3 runs at load 7-30 on 16 CPUs, wall and CPU seconds at -n 0 / 4 / 16: 1 module 6 / 11 / 15 s
# and 9 / 30 / 133 CPU-s; 8 modules 36 / 51 / 40 s and 37 / 101 / 303 CPU-s; 12 modules 79 / 82 /
# 54 s and 84 / 193 / 358 CPU-s, so serial matched 4 workers at less than half their CPU; 19
# modules 75 / 27 / 39 s and 75 / 89 / 357 CPU-s, so 4 workers ran 2.8 times faster than serial at
# about the same CPU. A source module selects a median of 3 test modules and a p90 of 12; 90%
# select at most 12.
DEFAULT_CI_TEST_SERIAL_MAX_FILES: Final[int] = 12
# The collected tests below which a narrowed run given no `-n` runs serially (#4472): the issue's
# selection of 7 test modules held 399 slow tests, which ran serially past the 1800 s timeout.
# The count is the run's own collection, narrowed by its `-k` filter; the file count above decides
# only when that collection fails, or when more target modules than this limit, with no `-k`
# filter, hold more tests than it (#5606).
DEFAULT_CI_TEST_SERIAL_MAX_TESTS: Final[int] = 50
# The most workers of a narrowed run, and fewer when PYTEST_XDIST_AUTO_NUM_WORKERS is smaller
# (#5606): a runner pod sets it to its CPU limit, and an explicit `-n` skips it.
DEFAULT_CI_TEST_NARROWED_WORKERS: Final[int] = 4
# The time limit of the collection that counts the tests of a narrowed run (#5606). The collection
# is a second pytest session, and the start-up of pytest is most of its time. Measured wall time:
# 6 to 8 s for 1 module and 7 s for the 7 modules of #4472 at a load of 1 to 6 on 16 CPUs, 22 s for
# the 7 modules with a cold cache, 55 s for the whole suite, and 23 to 47 s for a narrowed
# selection at a high load. 120 s is above 2.5 times the slowest narrowed sample and far below the
# 1800 s limit of the run, so it fires first and the run falls back to the file count.
DEFAULT_CI_TEST_COLLECTION_TIMEOUT_SECONDS: Final[float] = 120.0
# A shard of the suite inside a 20-minute job (#4677). The row stops first, so its line names the
# test row and not the job limit (#4683).
DEFAULT_CI_TEST_SHARD_TIMEOUT_SECONDS: Final[float] = 900.0
# The coverage-index build took 1,627 s of its old 1,800 s bound once (measured, #4683). The new
# bound leaves room for one slow run and keeps the build off the test row's bound.
DEFAULT_CI_COVERAGE_INDEX_TIMEOUT_SECONDS: Final[float] = 3600.0
# `devops ci job-time` (#2699): how many of the last runs of the test job its mean covers. The
# issue #3050 states the mean over 20 runs of `main`.
DEFAULT_CI_JOB_TIME_RUNS: Final[int] = 20
# The most runs whose jobs one read of `devops ci job-time` asks for (#6734). The release image jobs
# run only on a push that makes a release: on 2026-11-22, 21 of the last 100 runs of release.yml
# made one, and the tenth release run was run 48, so 100 runs give 10 release runs room twice
# over. 100 runs are one page of the listing. A job name that no run holds then costs 101 requests
# and a short read, not one request for each of the 2,385 runs and the 5 min timeout of the job.
DEFAULT_CI_JOB_TIME_MAX_RUNS: Final[int] = 100
# `devops ci` gate slots (#2336): one slot for each this many CPUs, at least one. The full suite
# starts one pytest worker for each CPU, so a gate saturates a host alone. On 16 CPUs on
# 2026-10-27, 11189 tests took 247 s alone, inside the 300 s test budget, and two gates side by
# side took 440 s each and used 926 of the 2048 process ids of the container; two gates finished
# both jobs only 11% sooner than two in turn. So 16 CPUs give 1 slot, 32 give 2, and the 4-CPU
# GitHub runner gives 1, where a single job never waits.
DEFAULT_CI_GATE_CPUS_PER_SLOT: Final[int] = 16
# How long a gate that waits for a slot sleeps before it tries the slots again.
DEFAULT_CI_GATE_POLL_SECONDS: Final[float] = 2.0
# How long one `openspec` command may run before the gate stops it. Each ran in 0.3 to 1.5 s
# against the pinned 1.14.3 on 2026-10-22 (ADR 0010); the bound is a hang bound, since an earlier
# release of the tool hung `validate --all` under pre-commit.
DEFAULT_OPENSPEC_COMMAND_TIMEOUT_SECONDS: Final[float] = 120.0
DEFAULT_TRIVY_HIGH_SEVERITY: str = "HIGH,CRITICAL"
DEFAULT_KUBECONFORM_VERSION: str = "master"
DEFAULT_PACKAGE_ECOSYSTEM: str = "PyPI"
DEFAULT_SRC_DIR: str = "src"
DEFAULT_DOCS_FORMAT: str = "markdown"
DEFAULT_TABLE_FORMAT: str = "table"
DEFAULT_MAX_RETRIES: int = 3
DEFAULT_EMBEDDING_BATCH_SIZE: int = 64
DEFAULT_RAG_MAX_CHUNKS_PER_FILE: int = 20
DEFAULT_FILE_FORMAT_AUTO: Literal["text", "bytes", "json", "yaml", "yml", "auto"] = "auto"
DEFAULT_CURRENT_PATH: Path = Path(".")
# The directory `devops scan workflows` audits: GitHub Actions workflows and composite actions.
DEFAULT_WORKFLOWS_SCAN_PATH: Path = Path(".github")

# ── Kubernetes, Port Forward & Homelab Defaults ───────────────────────────────
# The names of the live objects of the homelab, which the settings of the same names take as
# their default (#5131): the root Applications of Argo CD (app of apps, the outer one first), the
# Applications of the Gitea stack, the Mattermost team, and the Cloudflare Access application and
# its two policies, which a sync finds by name.
DEFAULT_ARGOCD_ROOT_APPLICATIONS: tuple[str, ...] = ("bootstrap", "cluster")
DEFAULT_GITEA_APPLICATIONS: tuple[str, ...] = ("gitea", "gitea-manifests")
DEFAULT_GITEA_GITHUB_BRANCHES: tuple[str, ...] = ("main",)
DEFAULT_MATTERMOST_TEAM: str = "homelab"
DEFAULT_CLOUDFLARE_ACCESS_APPLICATION_NAME: str = "Homelab Ingress"
DEFAULT_CLOUDFLARE_ACCESS_ALLOW_POLICY_NAME: str = "Allow homelab authorized emails"
DEFAULT_CLOUDFLARE_ACCESS_BYPASS_POLICY_NAME: str = "homelab-public-ip-bypass"
DEFAULT_K8S_NAMESPACE: str = "default"
DEFAULT_OBSERVABILITY_NAMESPACE: str = "observability"
DEFAULT_K8S_STACK: str = "infra"
DEFAULT_K8S_ALL_STACK: str = "all"
DEFAULT_K8S_TLS_SECRET_NAME: str = "homelab-tls"
DEFAULT_CERT_COMMON_NAME: str = "homelab.local"
DEFAULT_K8S_LOGS_TAIL: int = 100
DEFAULT_HTTP_PROBE_TIMEOUT_SECONDS: float = 0.8
DEFAULT_REST_HOST: str = "127.0.0.1"
# The local port of `devops k8s tunnel`, which forwards the Kubernetes API route of the
# Cloudflare tunnel (k8s/README.md, "The Kubernetes API at k8s.<domain>").
DEFAULT_K8S_TUNNEL_PORT: int = 16443
DEFAULT_REST_PORT: int = 8000
DEFAULT_MCP_PORT: int = 8000
DEFAULT_ARGOCD_PORT: int = 8080
DEFAULT_GRAFANA_PORT: int = 8030
DEFAULT_GRAFANA_FOLDER_ID: int = 0
DEFAULT_PROMETHEUS_PORT: int = 8090
DEFAULT_TEMPO_PORT: int = 3200
DEFAULT_OTEL_PORT: int = 4318
DEFAULT_PYROSCOPE_PORT: int = 4040
DEFAULT_OLLAMA_PORT: int = 11434
DEFAULT_OPEN_WEBUI_PORT: int = 3000
DEFAULT_QDRANT_PORT: int = 6333
DEFAULT_VALKEY_PORT: int = 6379
DEFAULT_PROMETHEUS_QUERY_RANGE_START: str = "1h"
DEFAULT_PROMETHEUS_QUERY_RANGE_STEP: str = "60s"
# ── Git Defaults ──────────────────────────────────────────────────────────────
DEFAULT_CLEAN_WORKSPACE_DAYS: int = 7
DEFAULT_PR_LIMIT: int = 30

# ── Telemetry Defaults ────────────────────────────────────────────────────────
DEFAULT_OTEL_COUNTER_AMOUNT: float = 1.0
DEFAULT_OTEL_TEST_TIMEOUT: float = 1.0
DEFAULT_OTEL_SHUTDOWN_TIMEOUT_MS: int = 50
# Longest a command's exit waits for telemetry exports still in flight.
DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS: float = 1.0
# Milliseconds between two metric exports of a process that runs on, such as the command of a Job
# pod, when `OTEL_METRIC_EXPORT_INTERVAL` is not set: the default of the OpenTelemetry SDK (#5916).
DEFAULT_OTEL_METRIC_EXPORT_INTERVAL_MS: float = 60000.0
# The most export payloads that wait for the two export threads of one client (#4116). A collector
# that answers slowly for hours would else leave every payload in an unbounded queue. A payload
# past the cap is dropped and counted in `export_dropped`.
DEFAULT_OTEL_EXPORT_QUEUE_MAX_PAYLOADS: int = 256
# How often an interactive user is told, per endpoint, that telemetry exports fail.
DEFAULT_OTEL_WARNING_INTERVAL_SECONDS: int = 86400
DEFAULT_TELEMETRY_TEST_NAME: str = "devops-cli.manual_test"
# `telemetry profile` polls Tempo until a trace stops growing, for at most this long.
DEFAULT_TELEMETRY_PROFILE_POLL_SECONDS: float = 10.0
DEFAULT_TELEMETRY_PROFILE_POLL_INTERVAL_SECONDS: float = 0.5
# Longest one weaver call may take in `telemetry semconv refresh`; packaging the GenAI
# registry, two git clones included, took about 9 s.
DEFAULT_SEMCONV_WEAVER_TIMEOUT_SECONDS: float = 300.0

# ── AI Context Packing & AST Defaults ────────────────────────────────────────
DEFAULT_CONTEXT_PACKING_MAX_TOKENS: int = 1500
DEFAULT_REPOMAP_MAX_FILES: int = 100
DEFAULT_REPOMAP_MAX_FILE_SIZE_BYTES: int = 50 * 1024 * 1024  # 50 MiB
DEFAULT_JSON_REPAIR_MAX_LENGTH: int = 50 * 1024 * 1024  # 50 MiB
DEFAULT_TOOL_EXTRACT_PAGE_SIZE: int = 32 * 1024  # 32 KiB
DEFAULT_TOOL_EXTRACT_OVERLAP: int = 1024  # 1 KiB

# ── AI Web Search Defaults ──────────────────────────────────────────────────────
# The providers that `web_search` can ask (#3925). The default list is the order of the asks: a
# provider that is not configured is skipped, and `searxng` is not configured without its address.
SearchProviderName = Literal["searxng", "duckduckgo", "firecrawl"]
DEFAULT_SEARCH_PROVIDERS: Final[tuple[SearchProviderName, ...]] = (
    "searxng",
    "duckduckgo",
    "firecrawl",
)
DEFAULT_SEARCH_LANGUAGE: str = "en"
DEFAULT_WEB_SEARCH_LIMIT: int = 5
# The time after which a search starts no more providers.
DEFAULT_WEB_SEARCH_DEADLINE_SECONDS: float = 60.0
# A query holds at most this many characters and words.
DEFAULT_WEB_SEARCH_QUERY_MAX_CHARS: int = 400
DEFAULT_WEB_SEARCH_QUERY_MAX_WORDS: int = 50
DEFAULT_FIRECRAWL_SEARCH_URL: str = "https://api.firecrawl.dev/v2/search"
DEFAULT_FIRECRAWL_TIMEOUT_SECONDS: float = 30.0
# The search of DuckDuckGo (#3876). The region and the safe-search level are the defaults of the
# `ddgs` package, and the URL is the one of its engine.
DEFAULT_DUCKDUCKGO_SEARCH_URL: str = "https://html.duckduckgo.com/html/"
DEFAULT_DUCKDUCKGO_TIMEOUT_SECONDS: float = 15.0
DEFAULT_DUCKDUCKGO_REGION: str = "us-en"
DEFAULT_DUCKDUCKGO_SAFESEARCH: str = "moderate"
# The SearXNG provider (#3927). The categories are those of the engines that the manifest keeps: the
# general engines, the technical ones (`it`) and the scientific ones (`science`). The live check of
# #3929 holds them to the pinned image. The reply holds the text of up to 20 results, so the cap
# leaves room.
DEFAULT_SEARXNG_CATEGORIES: str = "general,it,science"
DEFAULT_SEARXNG_TIMEOUT_SECONDS: float = 30.0
DEFAULT_SEARXNG_MAX_REPLY_BYTES: int = 1024 * 1024  # 1 MiB

# ── AI Page Text Defaults (Crawl4AI service) ────────────────────────────────────
# Seconds that the Crawl4AI service may take to load and convert one page. Its own wall-clock
# limit is 300 s; a page that is not ready by then is a failure for the caller too.
DEFAULT_CRAWL4AI_TIMEOUT_SECONDS: float = 120.0
# Characters of page text that a fetch returns. The rest is cut, and `truncated` is true.
DEFAULT_PAGE_TEXT_MAX_CHARS: int = 100_000
# Bytes of one reply that the client reads. A larger reply is refused. Each character of text takes
# up to 4 bytes of UTF-8, and the JSON frame adds a little.
DEFAULT_CRAWL4AI_MAX_REPLY_BYTES: int = 2 * 1024 * 1024  # 2 MiB

# ── Crawl4AI Check Defaults (`devops k8s crawl4ai-check`, #3894) ────────────────
# Local port of the `kubectl port-forward` to Service `crawl4ai`. It differs from the port 11235
# that docs/CLUSTER.md gives for `devops ai fetch-page`, so the check never meets a forward of a person.
DEFAULT_CRAWL4AI_CHECK_LOCAL_PORT: int = 11236
# Seconds that one request of the check may take. A refusal is fast; a slow reply is a failure.
DEFAULT_CRAWL4AI_CHECK_TIMEOUT_SECONDS: float = 30.0

# ── SearXNG Check Defaults (`devops k8s searxng-check`, #3929) ──────────────────
# Local port of the `kubectl port-forward` to Service `searxng`. It differs from the port 8080 that a
# person may forward for `search.searxng_url`, so the check never meets a forward of a person.
DEFAULT_SEARXNG_CHECK_LOCAL_PORT: int = 8081

# ── MCP Server Check Defaults (`devops k8s mcp-server-check`, #7348) ───────────
# Local port of the `kubectl port-forward` to Service `mcp-server`.
DEFAULT_MCP_SERVER_CHECK_LOCAL_PORT: int = 18001
DEFAULT_MCP_SERVER_CHECK_TIMEOUT_SECONDS: float = 30.0

# ── Service Probe Defaults (throwaway pod and port-forward of `devops_cli.k8s.service_probe`) ──
# Seconds that a forward has to answer its health route before the check stops.
DEFAULT_SERVICE_FORWARD_WAIT_SECONDS: float = 30.0
DEFAULT_SERVICE_FORWARD_POLL_SECONDS: float = 0.5
# Seconds that a throwaway pod has to reach the phase Running, and seconds that one TCP probe waits.
DEFAULT_PROBE_POD_START_SECONDS: int = 120
DEFAULT_PROBE_CONNECT_SECONDS: int = 3
# The pod stops itself after this time, so a pod that `kubectl delete` missed does not stay.
DEFAULT_PROBE_POD_LIFETIME_SECONDS: int = 600
# Seconds that an HTTP probe retries a refused connection, its overall deadline, and one wait between
# two attempts.
DEFAULT_PROBE_WAIT_SECONDS: int = 20
DEFAULT_PROBE_TIMEOUT_SECONDS: int = 60
DEFAULT_PROBE_RETRY_SECONDS: int = 2

DEFAULT_SIGNATURE_BODY: str = "..."
DEFAULT_TOOL_INTERFACE_FORMAT: Literal["python", "markdown"] = "python"
DEFAULT_PROJECT_VERSION: str = "0.1.0"

DEFAULT_FINDING_STATUS: str = "UNVERIFIED"
DEFAULT_SYNTHESIZED_TEST_STATUS: str = "UNEXECUTED"
DEFAULT_AGENT_NAME: str = "Assistant"
DEFAULT_AGENT_SYSTEM_PROMPT: str = "You are a helpful DevOps assistant."
DEFAULT_INVARIANT_REMINDER_ID: str = "invariants"
DEFAULT_INVARIANT_REMINDER_CHARS: int = 120
DEFAULT_CHAT_INVARIANTS: tuple[str, ...] = (
    "Never echo plaintext secrets, tokens, private keys, or the contents of hidden or .gitignored files.",
    "Never write concrete internal hostnames, private RFC 1918 addresses, private registries, or homelab topology into any artifact; examples use example.com, RFC 5737 blocks, or localhost.",
    "Never lower, relax, bypass, or disable a security standard, quality threshold, or compliance check unless explicitly instructed by the user.",
    "Never push with --no-verify or before the pre-push hook passes. Never commit or push directly to main.",
)
DEFAULT_EMBEDDING_PROVIDER_NAME: str = "devops-cli"
DEFAULT_EMBEDDING_INPUT_TYPE: Literal["query", "document"] = "query"
DEFAULT_EMBEDDING_CURRENCY: str = "USD"

# ── Valkey Defaults ─────────────────────────────────────────────────────────
DEFAULT_VALKEY_TIMEOUT_SECONDS: float = 2.0
# The circuit breaker of the Valkey cache tier (`devops_cli.valkey.cache`, #2073). One failed
# command opens it: a failed command can cost the full `valkey.timeout`, and a miss costs only the
# work that the cache saves. For the cooldown the tier sends no command, and then one trial
# command decides. The caches of a process share one tier (#1992), so an outage costs one
# connection attempt in each 60 s for the whole process. The cooldown is pybreaker's own default
# `reset_timeout` and the pause of the RAG lookups.
DEFAULT_VALKEY_CACHE_BREAKER_FAILURES: int = 1
DEFAULT_VALKEY_CACHE_BREAKER_COOLDOWN_SECONDS: float = 60.0
# The cache tier waits at most this long for a connection, and at most `valkey.timeout` (#1992).
# A silent Valkey host then costs 0.25 s, not the 2.0 s of `valkey.timeout`. Measured on
# 2026-10-29: a loopback connect took at most 0.6 ms, and a connect to a Service on another node
# of the homelab took at most 0.4 ms, so the bound is more than 400 times the slowest connect.
DEFAULT_VALKEY_CACHE_CONNECT_TIMEOUT_SECONDS: float = 0.25
# The project brain in the cache Valkey (#4668, ADR 0023 section 2). A value whose encoded form is
# over this bound stays in the in-process tier: ADR 0023 section 2 sets 1 MiB. A record of a
# shared snapshot keeps both its JSON and its zlib form under it, so a reader expands no value
# past it.
DEFAULT_BRAIN_VALUE_MAX_BYTES: int = 1_048_576
# The entries of the in-process tier of one tiered mapping. A PyPI fact holds about 1 KB, so a
# full tier holds about 1 MB.
DEFAULT_BRAIN_MEMORY_ENTRIES: int = 1024
# How long a tool fact of PyPI or deps.dev is kept, in memory and in Valkey: 24 hours.
DEFAULT_BRAIN_FACT_TTL_SECONDS: int = 86_400
# The cached issue object of a repository lives 24 hours after its last write (#6013).
DEFAULT_BRAIN_ISSUE_TTL_SECONDS: int = 86_400
# A cached issue object older than this sends a conditional revalidation request (#6013).
DEFAULT_BRAIN_ISSUE_MAX_AGE_SECONDS: int = 3_600
# The shared listing snapshot of a repository lives 7 days after its last write (#4668).
DEFAULT_BRAIN_SNAPSHOT_TTL_SECONDS: int = 604_800
# A load of a shared snapshot stops after this time and the reader takes the local copy or reads
# GitHub (#4668). The time starts when the load misses the records that its process knows, and
# covers the wait for the scan of another lane, the `HSCAN`, and the inflate and validation of
# the records (#6614). Each command keeps the shorter bound of `valkey.timeout`.
DEFAULT_BRAIN_SNAPSHOT_LOAD_BUDGET_SECONDS: float = 20.0
# A load of a shared snapshot expands at most this sum of record JSON, and is a miss past it
# (#6611). The bound limits the expanded bytes, not the zlib bytes. The local devops-cli snapshot
# of 2026-11-21 held 6,616 records with 37,927,266 bytes of JSON (14,256,837 bytes with zlib), so
# 128 MiB is 3.5 times that snapshot. A larger bound lets a few lanes that load at the same time
# come near the memory limit of the Service.
DEFAULT_BRAIN_SNAPSHOT_LOAD_MAX_BYTES: int = 134_217_728
# The fields that one `HSCAN` of a shared snapshot asks for, and that one `HSET` of a full write
# sends. 500 records are about 1 MB with zlib.
DEFAULT_BRAIN_SNAPSHOT_SCAN_COUNT: int = 500
# The temporary key of a full write lives this long, so a killed writer leaves no key without an
# end.
DEFAULT_BRAIN_SNAPSHOT_TEMPORARY_TTL_SECONDS: int = 600
# A process reads the visibility of a repository again after this time (#4668). A process saves
# the shared copy only with a public answer, and an unknown answer removes a copy whose last save
# is older than this time (#6611). Thus the copy of a repository that became private goes at most
# two times this time after the change, at the first run after that: the 1 hour that the owner
# accepted on 2026-11-21.
DEFAULT_BRAIN_VISIBILITY_TTL_SECONDS: float = 1800.0
# A process reads the visibility of a repository again after this time when its last read failed
# (#6611). In this time the process does not use or write the shared copy, keeps a copy whose
# last save is younger than `DEFAULT_BRAIN_VISIBILITY_TTL_SECONDS` and removes an older one. A
# process that is out of GitHub quota sends no visibility read for each lane round.
DEFAULT_BRAIN_VISIBILITY_FAILURE_TTL_SECONDS: float = 60.0
# Commands wait at most this long on the run index before keeping a run locally only.
DEFAULT_RUNS_INDEX_TIMEOUT_SECONDS: float = 2.0

# ── Sparse Lexical (BM25) Ranking Defaults ───────────────────────────────────
# Term-frequency saturation and length-normalisation constants. These are the values
# established by the Okapi BM25 literature and used unchanged across both consumers.
DEFAULT_BM25_K1: float = 1.5
DEFAULT_BM25_B: float = 0.75
# ── Qdrant Vector Quantization ───────────────────────────────────────────────
# Store vectors as int8 rather than float32. Trades a small amount of recall for roughly
# a quarter of the memory footprint, which keeps a large index viable on a workstation.
DEFAULT_QDRANT_QUANTIZATION_ENABLED: bool = True
# Quantile bounding the int8 range, discarding extreme outliers that would otherwise
# compress the scale for every other value.
DEFAULT_QDRANT_QUANTIZATION_QUANTILE: float = 0.99

# ── Client-Side Metric Analysis ──────────────────────────────────────────────
# Standard deviations from the mean before a sample is reported as anomalous.
DEFAULT_ANOMALY_Z_THRESHOLD: float = 3.0
# Minimum series length before anomaly detection runs. Below this a baseline cannot be
# established, and a reported "anomaly" would be noise dressed as signal.
DEFAULT_ANOMALY_MIN_SAMPLES: int = 8
# Exponential smoothing factor; higher values track level shifts faster.
DEFAULT_EWMA_ALPHA: float = 0.3
# Samples projected beyond the observed window.
DEFAULT_FORECAST_HORIZON_SAMPLES: int = 5

# ── Grafana Panel Layout ─────────────────────────────────────────────────────
# Default panel height in grid rows, and the single-row height Grafana uses for section
# separators.
DEFAULT_GRAFANA_PANEL_HEIGHT: int = 8
DEFAULT_GRAFANA_ROW_HEIGHT: int = 1

# ── Watcher Defaults ────────────────────────────────────────────────────────
DEFAULT_FILE_WATCHER_DEBOUNCE_MS: int = 500
DEFAULT_FILE_WATCHER_INTERVAL_SECONDS: float = 0.5
DEFAULT_FILE_WATCHER_NAME: str = "file_watcher"
DEFAULT_RESOURCE_WATCHER_INTERVAL_SECONDS: float = 2.0
DEFAULT_RESOURCE_WATCHER_NAME: str = "resource_watcher"

# ── Project, Security & SBOM Defaults ───────────────────────────────────────
DEFAULT_PROJECT_NAME: str = "devops-cli"
DEFAULT_DEPENDENCY_MIN_SEVERITY: str = "HIGH"
DEFAULT_MAX_COMPLEXITY: int = 10
DEFAULT_QUANTIZATION_BITS: int = 16

DEFAULT_SANDBOX_NAME: str = "app-sandbox"
DEFAULT_SANDBOX_MEMORY: str = "2g"
DEFAULT_SANDBOX_CPUS: float = 2.0
DEFAULT_SANDBOX_PIDS_LIMIT: int = 256
DEFAULT_SANDBOX_NETWORK: str = "isolated"
# ── Kubernetes & Argo Defaults ──────────────────────────────────────────────
DEFAULT_CHAOS_DURATION_SECONDS: int = 30
DEFAULT_ARGOCD_NAMESPACE: str = "argocd"
DEFAULT_LLM_NAMESPACE: str = "llm"
DEFAULT_BOOTSTRAP_STACK: str = "infra"
DEFAULT_LOG_QUERY_LIMIT: int = 100
DEFAULT_LOG_QUERY_SINCE: str = "1h"
DEFAULT_LOG_TAIL_LINES: int = 100
DEFAULT_LOG_MAX_LINE_CHARS: int = 65536
DEFAULT_K8S_POLICY_ENGINE: str = "kyverno"
DEFAULT_ARGO_FLEET_NAME: str = "default-fleet"
DEFAULT_ARGO_FLEET_CONCURRENCY: int = 3
# `gh label list` stops at 30 unless asked for more; .github/labels.yml alone holds 31.
DEFAULT_GH_LABEL_LIST_LIMIT: int = 1000
# The releases that `devops gh metrics` reads. `--emit-telemetry` refuses another value, so the
# project series holds the same releases as the snapshots of the metrics row (#4690).
DEFAULT_PROJECT_METRICS_RELEASE_LIMIT: int = 10
DEFAULT_PR_UPDATE_HEAD_POLL_ATTEMPTS: int = 6
DEFAULT_PR_UPDATE_HEAD_POLL_INTERVAL_SECONDS: float = 5.0
# GitHub links the issue a new pull request closes a moment after it opens (#5112).
DEFAULT_PR_CREATE_CLOSING_POLL_ATTEMPTS: int = 6
DEFAULT_PR_CREATE_CLOSING_POLL_INTERVAL_SECONDS: float = 5.0
# Wait long enough for code PR shards and aggregate checks to settle under default options (#5417).
DEFAULT_PR_MONITOR_TIMEOUT_SECONDS: int = 600
DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS: float = 30.0
DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS: float = 120.0
# The wall-clock bound on one gh process walking every `Link` page of a `devops gh api
# --paginate` read that gh keeps (#983, #4737): sized for a listing of about
# DEFAULT_GH_MAX_PAGINATED_PAGES pages of 100 items, not 100 pages of 30 s each.
DEFAULT_GH_API_PAGINATE_TIMEOUT_SECONDS: float = 300.0
DEFAULT_GH_MAX_RETRIES: int = 2
DEFAULT_GH_RESOURCE: str = "core"
# `gh auth token` answers locally; a hung keyring must not stall the first gh or git call (#767).
DEFAULT_GH_AUTH_TOKEN_TIMEOUT_SECONDS: float = 5.0
# A loaded host can start gh slower than the timeout above. One more attempt keeps a valid login
# from reading as an authentication error (#4940).
DEFAULT_GH_AUTH_TOKEN_ATTEMPTS: int = 2
# A GitHub App installation token expires one hour after GitHub makes it. The process mints a new
# one when less than this is left, so a gh or git child that starts with the token can finish.
DEFAULT_GITHUB_APP_TOKEN_RENEW_SECONDS: float = 600.0
DEFAULT_GH_MAX_PROJECT_MUTATIONS_PER_SYNC: int = 25
DEFAULT_GH_QUOTA_MAX_AGE_SECONDS: float = 300.0
# How long `gh api rate_limit` may run when the ledger refreshes a quota; past it the quota is
# left unread (#983).
DEFAULT_GH_QUOTA_REFRESH_TIMEOUT_SECONDS: float = 10.0
DEFAULT_GH_MAX_PAGINATED_PAGES: int = 100
DEFAULT_GH_REST_PER_PAGE: int = 100
# How many GET answers one GitHub session keeps with their ETags, in memory, for its next GET of
# the same URL to be conditional (#983). An entry is one answer: a page that links a next one, at
# most DEFAULT_GH_REST_PER_PAGE items, or a `rest()` GET's answer such as a pull request's diff; a
# page that links none is not kept. A roadmap poll's listings and a PR monitor's reads fit well
# inside it, and the URL read longest ago goes first.
DEFAULT_GH_SESSION_ETAG_CACHE_SIZE: int = 64
# The most bytes the same store holds (#4116). A diff has no size bound, so the count alone left
# the memory of the roadmap Service unbounded: the text of an answer, or of its encoded JSON, is
# counted once when it is stored. An answer above the whole budget is returned and not stored. A
# quarter of the memory request of the Service container.
DEFAULT_GH_SESSION_ETAG_CACHE_BYTES: int = 64 * 1024 * 1024
# Board reads page GraphQL's `ProjectV2.items` this many items at a time, its largest page (#1125).
DEFAULT_GH_PROJECT_ITEM_PAGE_SIZE: int = 100
# A board read stops before a page, and refuses before it starts, while GraphQL reports fewer
# points left than this: 5% of the 5,000-point hourly budget stays for the run's writes and for
# the other tools sharing the identity (#1125).
DEFAULT_GH_GRAPHQL_BUDGET_FLOOR: int = 250
# An OpenTofu plan on a `tf/github` stack preserves 5% of the 5,000-point hourly REST core
# budget for concurrent writes and shared GitHub callers (#5320).
DEFAULT_TF_GITHUB_CORE_BUDGET_FLOOR: int = 250
# What one page of a board read is taken to cost before the run has read a page and measured it:
# GitHub charges a hundredth of the connection requests a query may make, rounded and at least 1,
# and a page of 100 items with their field values may make 101 (#1125).
DEFAULT_GH_PROJECT_ITEM_PAGE_POINTS: int = 1
DEFAULT_GH_PROJECT_FIELD_LIMIT: int = 100
DEFAULT_GH_PROJECT_OPTION_COLOR: str = "GRAY"
# Closes and reopens read from one issue's timeline in one GraphQL request (#742).
DEFAULT_GH_ISSUE_TIMELINE_LIMIT: int = 100
# `devops roadmap intake` (#742): the nearest items the model judges, and how much of an issue's
# text it embeds and shows the model.
DEFAULT_ROADMAP_INTAKE_SHORTLIST: int = 5
DEFAULT_ROADMAP_INTAKE_TEXT_CHARS: int = 4000
DEFAULT_ROADMAP_INTAKE_EXCERPT_CHARS: int = 600
DEFAULT_ROADMAP_INTAKE_REASON_CHARS: int = 240
# The snapshot of the issue listing that `devops roadmap intake` keeps between runs (#4448): a
# snapshot whose last full read is older than the max age is read in full again, so an issue that
# left the repository leaves the snapshot. Each incremental read starts the overlap before the
# watermark, so a change that GitHub lists late is read again.
DEFAULT_ROADMAP_INTAKE_SNAPSHOT_MAX_AGE_HOURS: int = 24
DEFAULT_ROADMAP_INTAKE_SNAPSHOT_OVERLAP_SECONDS: int = 60
# The project review catalog (#4692). The OpenSpec reader runs `openspec show` in these workers: a
# 7-day window archived 406 changes at about 0.2 s each.
DEFAULT_ROADMAP_REVIEW_OPENSPEC_WORKERS: int = 4
# The project namespaces whose workloads the project review can name (#6615): the 15 objects of
# `kind: Namespace` in namespaces.yaml of the environment tree. The `namespace:` of each
# kustomization there is one of them, except `object-store-build-test`: the build test of
# object-store/build-test makes that namespace for its run and deletes it after (#4750). A `rows`
# fact that groups or joins by namespace or pod reads only these namespaces.
DEFAULT_ROADMAP_PROJECT_REVIEW_NAMESPACES: Final[tuple[str, ...]] = (
    "agents",
    "argo-workflows",
    "argocd",
    "cert-manager",
    "cloudflared",
    "cnpg-system",
    "devops",
    "gitea",
    "llm",
    "logging",
    "mattermost",
    "mattermost-operator",
    "monitoring",
    "object-store",
    "otel",
)
# Project review incident trigger defaults decided by the owner on 2026-11-11 (#4714).
DEFAULT_ROADMAP_PROJECT_REVIEW_BURN_RATE_TRIGGER: float = 14.4
DEFAULT_ROADMAP_PROJECT_REVIEW_BURN_RATE_HOURS: float = 1.0
DEFAULT_ROADMAP_PROJECT_REVIEW_MIN_EVENTS: int = 20
DEFAULT_ROADMAP_PROJECT_REVIEW_BUDGET_USED_PERCENT: float = 50.0
DEFAULT_ROADMAP_PROJECT_REVIEW_ALERT_MINUTES: float = 30.0
DEFAULT_ROADMAP_PROJECT_REVIEW_REVERT_ON_MAIN: bool = True
# Defaults for the Service incident row (docs/guidelines/sre.md, #5477): starts in mode `plan`.
DEFAULT_ROADMAP_INCIDENT_MODE: Literal["off", "plan", "on"] = "plan"
DEFAULT_ROADMAP_INCIDENT_INTERVAL_MINUTES: int = 11
DEFAULT_ROADMAP_INCIDENT_BURN_RATE: float = 13.44
DEFAULT_ROADMAP_INCIDENT_BURN_RATE_HOURS: float = 1.0
DEFAULT_ROADMAP_INCIDENT_MIN_EVENTS: int = 20
DEFAULT_ROADMAP_INCIDENT_BUDGET_USED_PERCENT: float = 50.0
DEFAULT_ROADMAP_INCIDENT_CRITICAL_ALERT_MINUTES: float = 30.0
DEFAULT_ROADMAP_INCIDENT_RED_REQUIRED_CHECK: bool = True
DEFAULT_ROADMAP_INCIDENT_REVERT_ON_MAIN: bool = True
# `devops roadmap consolidate` (#1127): the most members one shortlist holds, and the most open
# items that may cite one path or one identifier before it counts as common to every item.
DEFAULT_ROADMAP_CONSOLIDATE_MEMBERS: int = 10
DEFAULT_ROADMAP_CONSOLIDATE_COMMON_CITATION: int = 8
# The most shortlists that one consolidate run judges with the model (#3740), and the most
# characters of the text of one item that the judge reads.
DEFAULT_ROADMAP_CONSOLIDATE_JUDGED: int = 10
DEFAULT_ROADMAP_CONSOLIDATE_TEXT_CHARS: int = 2000
# `devops review intake` (#2420): the longest title of a candidate made from a review finding.
DEFAULT_REVIEW_INTAKE_TITLE_CHARS: int = 200
# The minutes between two runs of a row are prime numbers (#2965): no two rows keep the same
# poll tick for long, and no row lands on a multiple of 5 minutes.
DEFAULT_ROADMAP_INTAKE_INTERVAL_MINUTES: int = 29
DEFAULT_ROADMAP_INBOX_DRAFT_DAYS: int = 7
DEFAULT_ROADMAP_INBOX_WAIT_DAYS: int = 7
DEFAULT_ROADMAP_STALL_HOURS: int = 24
# The score of the verdict needs fix of a bot pull request: a partial success (owner, 2026-11-16,
# #5968). Mergeable scores 1 and a discard of the work of the job 0.
DEFAULT_ROADMAP_VERDICT_PARTIAL_SCORE: float = 0.5
# How often refine is due on its own, besides its cross-job trigger (#1515).
DEFAULT_ROADMAP_REFINE_INTERVAL_MINUTES: int = 7
DEFAULT_ROADMAP_METRICS_INTERVAL_MINUTES: int = 13
# How often the rows `github_status` and `cloudflare_status` read their public status page
# (#4052). They send no GitHub request, so the setting of the metrics row does not slow them.
DEFAULT_ROADMAP_STATUS_PAGE_INTERVAL_MINUTES: int = 13
# How often the status-lane row `redeliver` asks GitHub to resend failed App deliveries (#4560).
DEFAULT_ROADMAP_REDELIVER_INTERVAL_MINUTES: int = 7
# Maximum age in days that GitHub keeps App hook deliveries eligible for redelivery (#4560).
DEFAULT_SERVICE_HOOK_DELIVERY_MAX_AGE_DAYS: int = 3
# The fewest minutes of hook deliveries that a read of the metrics row counts in the gauge of
# failed deliveries (#5017). A read counts from its last good read when that is earlier, because
# the time between two reads is the interval of the row and the wait for the next trigger (#6012).
DEFAULT_SERVICE_HOOK_DELIVERY_WINDOW_MINUTES: int = 15
# The deliveries of one hook in one page of a read of the metrics row: the most GitHub gives.
DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE: int = 100
# The most pages of deliveries of one hook that one read of the metrics row reads (#6012): 1000
# deliveries, about 3.7 hours of devops-cli on 2026-11-16, so a long stop of the row costs a
# bounded number of requests.
DEFAULT_SERVICE_HOOK_DELIVERY_MAX_PAGES: int = 10
# The most attempts to redeliver App hook deliveries that one round of the row `redeliver` sends
# (#7920). With the page cap of that row, a round sends at most 52 requests, so a round every
# 7 minutes stays below the hourly request budget of the Service.
DEFAULT_SERVICE_HOOK_REDELIVER_MAX_ATTEMPTS: int = 40
# The most list pages that one round of the row `redeliver` reads (#7920). A backlog that is longer
# continues in the next round from the page cursor that the ledger stores.
DEFAULT_SERVICE_HOOK_REDELIVER_MAX_PAGES: int = 12
# The most items one refine round takes. It is the only cap of a round (#2004).
DEFAULT_ROADMAP_REFINE_LIMIT: int = 7
# The most candidates one Service round of intake decides, one model call each (#1360).
DEFAULT_ROADMAP_INTAKE_LIMIT: int = 5
# `devops roadmap retitle` (#3486): the most items one run examines. A run asks the model once for
# each item that has no plan, so the cap bounds its spend.
DEFAULT_ROADMAP_RETITLE_LIMIT: int = 25
# How often the Service's `retitle` row is due (#3535). It bounds the delay of the title rule of the
# stage job to about one hour, and the model runs less often than the stage row.
DEFAULT_ROADMAP_RETITLE_INTERVAL_MINUTES: int = 61
# `devops roadmap alternatives` (#2650): the most items one run checks, and the days after which a
# check is old. The Service's row is due about six times a day (#2652).
DEFAULT_ROADMAP_ALTERNATIVES_LIMIT: int = 5
DEFAULT_ROADMAP_ALTERNATIVES_FIRST_PASS_LIMIT: int = 20
DEFAULT_ROADMAP_ALTERNATIVES_RECHECK_DAYS: int = 30
DEFAULT_ROADMAP_ALTERNATIVES_RETRY_DAYS: int = 3
DEFAULT_ROADMAP_ALTERNATIVES_INTERVAL_MINUTES: int = 239
# The deployed paths of a clone that the alternatives check reads for the tools in use that no
# manifest names: services, images and CLIs (#4661). Three source files name the programs, with no
# version, in place of the tools lock (#4363): `config/commands.py` the commands that devops-cli
# starts, `roadmap/runner_tools.py` each program that a Job needs or leaves out, and
# `infra/ansible_facts.py` the Ansible commands.
DEFAULT_ROADMAP_ALTERNATIVES_INVENTORY_PATHS: tuple[str, ...] = (
    "k8s",
    "tf",
    ".devcontainer",
    "src/devops_cli/config/commands.py",
    "src/devops_cli/roadmap/runner_tools.py",
    "src/devops_cli/infra/ansible_facts.py",
)
# The PyPI JSON API reads of a package (`{name}` is one URL path segment) and its timeout.
DEFAULT_PYPI_PACKAGE_URL: str = "https://pypi.org/pypi/{name}/json"
DEFAULT_PYPI_TIMEOUT_SECONDS: float = 10.0
# The deps.dev read of the package versions that name a project as their source (`{project}` is
# the project key, such as `github.com/<owner>/<name>`, as one URL path segment) and its
# timeout (#4661).
DEFAULT_DEPS_DEV_PROJECT_URL: str = "https://api.deps.dev/v3/projects/{project}:packageversions"
DEFAULT_DEPS_DEV_TIMEOUT_SECONDS: float = 10.0
# The deps.dev read of the number of packages that depend on one package version (#4672):
# `{system}`, `{name}` and `{version}` are one URL path segment each.
DEFAULT_DEPS_DEV_DEPENDENTS_URL: str = (
    "https://api.deps.dev/v3alpha/systems/{system}/packages/{name}/versions/{version}:dependents"
)
# The timeout of one remote MCP tool call (#3221).
DEFAULT_ROADMAP_MCP_TIMEOUT_SECONDS: float = 30.0
# The ask-mode research call limit and answer expiry (#3915).
DEFAULT_ROADMAP_RESEARCH_MAX_CALLS_PER_RUN: int = 20
DEFAULT_ROADMAP_RESEARCH_ANSWER_EXPIRY_DAYS: int = 30
# The most items one stage run takes (#2654).
DEFAULT_ROADMAP_STAGE_LIMIT: int = 3
# The returns of a reply that the stage checks refuse (#4204, #4348, #4802): the planner sends the
# refused reply back with its problem this many times, for the first reply and for the revision of
# each repair round. A reply that is refused after the last return ends the item. In 7 days to
# 2026-11-11, one return ended 66 of about 110 failed stage rounds, and in 8 of 10 sampled items the
# returned reply had fewer problems; a plan with problems in two modules needs a third reply.
DEFAULT_ROADMAP_STAGE_GATE_RETURNS: int = 3
# The time budget of a stage Job (#5483): the p99 of a stage round of the Service was 6,547 s
# (2026-11-13), and the budget with the margin of `CONST_ROADMAP_STAGE_JOB_MARGIN_SECONDS` ends at
# the deadline of the Job, 10,800 s.
DEFAULT_ROADMAP_STAGE_TIME_BUDGET_SECONDS: int = 9000
# The stage Jobs that run at once (#4559): gives each stage pod its own `service.instance.id`
# series and keeps the default at 1 per the 2026-11-19 owner decision until #6319, #4563 and
# per-Job instance ids are in place (#6364).
DEFAULT_ROADMAP_STAGE_JOBS: int = 1
# The GitHub requests that one stage Job may send in an hour (#5483). The stage row of the Service
# sent 3,357 requests a day (about 140 an hour) on 2026-11-13; a Job starts with an empty cache.
# The measure of the first live Job sets the value.
DEFAULT_ROADMAP_STAGE_GITHUB_REQUESTS_PER_HOUR: int = 1000
# The repair rounds of a plan that the model review returns (#3039, #5066): the planner revises the
# plan this many times while the review has an open finding, and one more time while the last review
# fixes more earlier findings than it adds (#5409), up to
# `DEFAULT_ROADMAP_STAGE_VERIFY_REPAIR_ROUNDS_CEILING`. On 2026-11-12, 2 of 7 plans used both rounds
# while the plan still improved.
DEFAULT_ROADMAP_STAGE_VERIFY_REPAIR_ROUNDS: int = 2
# The limits that end an attempt of the stage, implement and fix-plan jobs are settings (#5440), so
# a person can change them in the ConfigMap with no release. Each default is the value of the
# constant that the setting replaced, so no configuration gives the same behavior. The settings
# load refuses a value above `CONST_ROADMAP_LIMIT_CEILING_FACTOR` times the default.
#
# The most repair rounds of a plan that the model review returns (#5066): of the setting
# `roadmap.stage.verify_repair_rounds`, and of the rounds that follow it while the last review
# fixes more earlier findings than it adds (#5409). A plan costs at most 5 review runs at this
# value. Each round is one more plan run with its gate returns (R), so one item makes at most
# 5R + 6 plan runs: 21 at the defaults, about 4.2 hours at the p90 of 728 s of 2026-11-11.
DEFAULT_ROADMAP_STAGE_VERIFY_REPAIR_ROUNDS_CEILING: int = 4
# The extra returns of one item past `roadmap.stage.gate_returns` (#4851). A reply that the checks
# refuse at the last return gets one more return when no finding of the reply before it stays and
# no finding has the fix class `never`. Each extra return is one plan run, so one reply gets at
# most R + 2 planner requests, and an item 5R + 7 plan runs at most: 22 at the defaults. On
# 2026-11-13, #5136 stopped at its third return while its findings went from 3 to 1 to 1 new one.
DEFAULT_ROADMAP_STAGE_GATE_RETURN_EXTENSIONS: int = 1
# The `plan_defect` failures of one item on the same body (#4491): the failure that reaches this
# count returns the item to New with the problems of its refused replies. In 48 hours, 5 of the 6
# plans that staged came after 2 refused plans, and 27 items failed more than 2 times.
DEFAULT_ROADMAP_STAGE_PLAN_DEFECT_LIMIT: int = 3
# The tool calls and the model requests of one plan run or review run of the stage job (#3037).
# The window of the model ends the run before the counts do
# (`CONST_ROADMAP_INVESTIGATION_REPLY_WINDOW_SHARE`), and the output tokens of the run have no count
# of their own: they are in the messages, which the window holds (#3206). The counts are the loop
# guard of the job, 6 to 7 times the old counts. The requests are a few more than the calls, for
# the tool-free turn near the limit and the retries of a reply.
DEFAULT_ROADMAP_STAGE_MAX_TOOL_CALLS: int = 200
DEFAULT_ROADMAP_STAGE_MAX_REQUESTS: int = 250
# The call budget of a stage run (#4346). The prompt of a run says how many tool calls it needs
# (`*_calls_advised`), and from the call `*_calls_notice` each tool answer ends with a notice to give
# the reply, with the tools still on. A plan run needs about 30 calls and a review run about 40: the
# runs of 7 days made 33 (plan) and 53 (review) calls in the middle and 43 and 107 at the 90th
# percentile, and a plan run of 113 calls filled the window of 256,000 tokens (2026-11-10). Each
# request sends the whole context again, so a run that reads on costs the sum of its contexts.
DEFAULT_ROADMAP_STAGE_PLAN_CALLS_ADVISED: int = 30
DEFAULT_ROADMAP_STAGE_PLAN_CALLS_NOTICE: int = 40
DEFAULT_ROADMAP_STAGE_REVIEW_CALLS_ADVISED: int = 40
DEFAULT_ROADMAP_STAGE_REVIEW_CALLS_NOTICE: int = 60
# The most Planned items before the stage job plans only P0 and P1 items (#3487, #3692). The
# Service delivers about two items a day, so 20 items wait about ten days: a plan that waits longer
# meets a changed default branch, and `messages.py` and `stage_change.py` appear in most plans.
DEFAULT_ROADMAP_STAGE_PLANNED_LIMIT: int = 20
# The most extra turns of an implement step (#3043): each fixes a failed check or asks for ticks.
DEFAULT_ROADMAP_IMPLEMENT_REPAIR_ROUNDS: int = 3
# The model requests and the tool calls of the run of one implement step (#2664). They are the loop
# guard of the job (#3206): 500 requests and 1,500 calls are 6 times the old counts, and without
# them the Job deadline would be the only stop of a model that loops.
DEFAULT_ROADMAP_IMPLEMENT_MAX_REQUESTS: int = 500
DEFAULT_ROADMAP_IMPLEMENT_MAX_TOOL_CALLS: int = 1500
# The consecutive failures that a tool may answer as a retry, such as an `edit_file` whose text is
# not found. `Coder` answers the next failure with a failed result and the run goes on; arguments
# that break the schema of the tool end the run. A successful call of a tool resets its count
# (`pydantic_ai/tool_manager.py`), so the count is of failures in a row. A failure is the model's
# to correct, as the harness's own file tools allow five.
DEFAULT_ROADMAP_IMPLEMENT_TOOL_RETRIES: int = 5
# The window of the rule `implement.extension` (ADR 0044, #4394), with
# `CONST_ROADMAP_IMPLEMENT_EXTENSION_MIN_EDITS`. Pilot 3 gave the numbers: the Job logs of 14 days
# (2026-10-27 to 2026-11-10), 33 labelled checkpoints from 28 items.
DEFAULT_ROADMAP_IMPLEMENT_EXTENSION_CALLS: int = 20
# How many times in a row a step sends a model request again when the provider fails it inside an
# open stream with the status 400 (#2794): a tool call that the model ended early, which the next
# sample can make whole. The resend adds to the retries of the client (`ai.max_retries`, #2500).
# The client retries only 5xx, 429 and connection errors, and the step only this 400, so a call
# gets at most (1 + `ai.max_retries`) * (1 + this value) sends.
DEFAULT_ROADMAP_IMPLEMENT_MODEL_RESENDS: int = 1
# The budgets of an implement step and of a run of an item (#3053). The tokens are the new tokens
# of the replies (#4387): the input tokens that the provider did not read from its cache, and the
# output tokens, summed over all requests of a step. A route that reports no cache reads, such as
# the local `devops-coder` group of the default ladder, counts each input token, as every route did
# before #4387, so its steps keep the room of the measured defaults: done steps used up to 5.9
# million (#2570), and stopped steps ran on to 10.5 million (#2554). The step budget is above the
# first and below the second. The largest item that finished its steps used 16.6 million (#2570).
# On the cached hosted route, a request of a runner Job gave about 1900 new tokens from 2026-10-28
# to 2026-11-11, so the time limit of the step stops it first. The step may take 90 minutes: one
# verification command may take 30 (`DEFAULT_ROADMAP_IMPLEMENT_COMMAND_TIMEOUT_SECONDS`). The time
# of the item is below the ceiling of the Job, so the stop of the budget comes before the deadline
# of the Job ends the run without a comment.
DEFAULT_ROADMAP_IMPLEMENT_STEP_TOKEN_BUDGET: int = 8_000_000
DEFAULT_ROADMAP_IMPLEMENT_ITEM_TOKEN_BUDGET: int = 20_000_000
DEFAULT_ROADMAP_IMPLEMENT_STEP_TIME_LIMIT_SECONDS: int = 5400
DEFAULT_ROADMAP_IMPLEMENT_ITEM_TIME_LIMIT_SECONDS: int = 12600
# The most stops of one failure class, and of one item, that a new runner image clears (#3481).
DEFAULT_ROADMAP_IMPLEMENT_DIGEST_CLEARS_PER_CLASS: int = 1
DEFAULT_ROADMAP_IMPLEMENT_DIGEST_CLEARS_PER_ITEM: int = 3
# The most Jobs that the Service starts to continue the run of one item whose Job ended without a
# result (#3721): two Jobs after the first, so a kill, an eviction or a stall costs at most two
# more runs.
DEFAULT_ROADMAP_IMPLEMENT_CONTINUATIONS_PER_ITEM: int = 2
# The tier of each step class of the model ladder (#3060) when no setting names another: the local
# gateway group of the implement task. One tier keeps every attempt on the same model until a
# person names a stronger tier, as `devops-reasoning`, after it.
DEFAULT_ROADMAP_IMPLEMENT_LADDER_TIERS: Final[tuple[str, ...]] = (DEFAULT_AI_IMPLEMENT_MODEL,)
# The most items one implement run takes (#2665).
DEFAULT_ROADMAP_IMPLEMENT_LIMIT: int = 1
# The effort values of the implement job's passes, in order (#3385): the job takes an item of the
# first effort, and an item of the next effort only when no item of the first is selectable.
DEFAULT_ROADMAP_IMPLEMENT_EFFORT: Final[tuple[str, ...]] = ("low", "medium")
# What the implement job takes when no `--filter` names another set (#2906, #2920): the Ready and
# Planned items of any type, priority and value. The effort setting picks the pass.
DEFAULT_ROADMAP_IMPLEMENT_FILTER: Final[tuple[str, ...]] = ("status=ready", "status=planned")
# How often the implement row is due on its own, besides its first run (#2667). A round only reads
# the Jobs and the plan; the Job itself runs for up to two hours.
DEFAULT_ROADMAP_IMPLEMENT_INTERVAL_MINUTES: int = 7
# The time limits of the implement job (#3206), in seconds, which the settings
# `roadmap.implement.request_timeout_seconds` and `command_timeout_seconds` change. The deadline of one model call is one clock over the whole
# call: every send of it and the read of the stream. It is more than a cold read of the largest
# window (about 90 s) and a reply at the output cap (a quarter of the window, 32,000 tokens) at the
# average rate of the longest measured call (38 tokens per second, about 840 s), and above the
# timeout of the router of the gateway config in the environment tree (900 s), so the gateway ends
# a stuck attempt and can retry it or fall back first (#5965). A command is one
# verification command, static check or hook of a step. The Job deadline ends a run that these
# limits do not.
DEFAULT_ROADMAP_IMPLEMENT_REQUEST_TIMEOUT_SECONDS: int = 1200
DEFAULT_ROADMAP_IMPLEMENT_COMMAND_TIMEOUT_SECONDS: int = 1800
# The deadline of a runner Job follows its progress (#3063). The stall is the time without a new
# line in the Job log that ends a run. It is above the longest wait in which the runner writes no
# line: a command, 1800 s (#3206). It was 600 s above the watch of the checks of a pull request,
# which the runner no longer runs (#6559). The extension is the time the deadline
# is kept ahead of the last progress, above the stall by the delay of a row (7 minutes) and a tick
# of the Service (151 s), so the Service sees a stall before the deadline passes. The ceiling is
# the cap of the admission policy of the Service's Jobs.
DEFAULT_ROADMAP_IMPLEMENT_DEADLINE_STALL_SECONDS: int = 4200
DEFAULT_ROADMAP_IMPLEMENT_DEADLINE_EXTENSION_SECONDS: int = 5400
DEFAULT_ROADMAP_IMPLEMENT_DEADLINE_CEILING_SECONDS: int = 14400
# The most implement Jobs that the Service creates for one repository at a time (#3064).
DEFAULT_ROADMAP_IMPLEMENT_MAX_PARALLEL_JOBS: int = 1
# The labels of the items the stage job takes when no setting and no option names others: every
# Ready item, of any type, priority, value and effort (#2906).
DEFAULT_ROADMAP_STAGE_FILTER: Final[tuple[str, ...]] = ("status=ready",)
# How often the stage row is due on its own, besides its first run and its cross-job trigger
# (#2659).
DEFAULT_ROADMAP_STAGE_INTERVAL_MINUTES: int = 37
# How often the fix_plan row is due on its own, besides its first run (#5061). A round takes at
# most one plan, and an item waits 6 hours between two attempts, so 53 minutes reaches 6 plans in
# less than 6 hours.
DEFAULT_ROADMAP_FIX_PLAN_INTERVAL_MINUTES: int = 53
# The seconds that one call of the step fix-plan may run before it makes no more model calls
# (#5363). The step checks the budget before each plan run and each review run, so one run that
# started before the end goes on: the longest run of the attempt on #5350 took 757 s (2026-11-13).
# A Job of `devops k8s run-job` has the deadline of its CronJob template (7200 s), and the hand-made
# fix-plan Jobs had 5400 s, so the budget, one more run, the push and the result line end before
# both. The attempts that repaired a plan took 2387 s to 3016 s (2026-11-12).
DEFAULT_ROADMAP_FIX_PLAN_TIME_BUDGET_SECONDS: int = 3600
# The attempts of the step fix-plan on one head of a plan pull request, and the revisions that it
# pushes to one pull request (#5061). ADR 0021 gives a fix unit at most 3 heads of one pull request
# by default.
DEFAULT_ROADMAP_FIX_PLAN_HEAD_ATTEMPTS: int = 2
DEFAULT_ROADMAP_FIX_PLAN_REVISIONS: int = 3
# The time limit of one trial of a Harbor task of an implement eval fixture, in seconds (#3104).
# The export command writes it into the task configuration (`task.toml`) of the task folder, and
# the task format of the pinned Harbor version reads it as the limit of the run of one trial. The
# option `--timeout` of `devops roadmap eval harbor export` sets it for one run.
DEFAULT_ROADMAP_EVAL_HARBOR_TIMEOUT_SECONDS: Final[int] = 600
# How often the plan_drift row is due on its own, besides its first run (#3968). A round fetches
# the head of each open plan pull request and runs the plan gates on it, so it is heavier than a
# stage_ready round.
DEFAULT_ROADMAP_PLAN_DRIFT_INTERVAL_MINUTES: int = 37
# How often the watch row is due on its own, besides its first run (ADR 0021, section 8; #5024).
DEFAULT_ROADMAP_WATCH_INTERVAL_MINUTES: int = 3
# How often the release_comments row is due on its own, besides its first run (#2917). Image
# Updater checks the registry every two minutes, so a roll is seen within this time plus the sync.
DEFAULT_ROADMAP_RELEASE_COMMENTS_INTERVAL_MINUTES: int = 11
# How often the onboard row checks managed repositories for missing project dependencies (#4664).
DEFAULT_ROADMAP_ONBOARD_INTERVAL_MINUTES: int = 241
# The tokens that the inputs of one implementation step may hold: the step's instructions, the
# `AGENTS.md` of the repository and the sections of the documents it routes the group to, the
# item, the change folder and the packed files of one task group. It is half of the default window
# of the implement task (128k), which leaves the other half for tool output and the model's turns
# (#2654, #3206). A test holds that the step budget and the reserve of the turns fit the window.
DEFAULT_ROADMAP_STAGE_STEP_TOKENS: Final[int] = DEFAULT_AI_IMPLEMENT_CONTEXT_WINDOW // 2
# The tools of a plan run of the stage job (#3238, #3243): `base` is the nine tools that read the
# staged commit, and `extended` adds `references`, `read_issue` and `find_issues`. The last two
# read GitHub through the client of the Service. `research` adds `search_web`.
StageToolset = Literal["base", "extended", "research"]
DEFAULT_ROADMAP_STAGE_TOOLSET: StageToolset = "extended"
# The toolsets of the implement and review jobs (#3244): `base` is the tools that each job holds today.
JobToolset = Literal["base"]
DEFAULT_ROADMAP_JOB_TOOLSET: JobToolset = "base"
# What a Jev decision step does (ADR 0044): `off` makes no request, `shadow` asks Jev and records the
# answer beside the real result, and `on` lets the answer decide.
JevMode = Literal["off", "shadow", "on"]
DEFAULT_ROADMAP_INTAKE_JEV: JevMode = "off"
# The mode of a row of ADR 0021 section 8: `off` is the stop switch, `plan` writes the plan to the
# log and nothing to GitHub, and `on` acts. Each new row starts in `plan` (rule 5).
RowMode = Literal["off", "plan", "on"]
DEFAULT_ROADMAP_FIX_PLAN_MODE: RowMode = "plan"
# The mode of the reference step of the alternatives check (#4672): `plan` until #6588.
DEFAULT_ROADMAP_ALTERNATIVES_REFERENCES: RowMode = "plan"
# Whether the alternatives check reads the brain digest of an item before its model call (#4682).
# The digest makes no decision and a brain that does not answer gives an empty digest, so it
# starts `on` (ADR 0023 section 1).
BrainDigestMode = Literal["off", "on"]
DEFAULT_ROADMAP_BRAIN_DIGEST: BrainDigestMode = "on"
# The cadence and mode of the row open, which opens the pull request of a pushed bot branch that
# has none (#5974). A round reads the heads of `origin` with git and sends no GitHub request while
# no branch waits, so it runs often. It starts in `plan`, as each new row does.
DEFAULT_ROADMAP_OPEN_INTERVAL_MINUTES: int = 7
DEFAULT_ROADMAP_OPEN_MODE: RowMode = "plan"
# The cadence, modes and caps of the step fix-conflict (#5019, #5028).
DEFAULT_ROADMAP_FIX_CONFLICT_INTERVAL_MINUTES: int = 37
DEFAULT_ROADMAP_FIX_CONFLICT_TIER1_MODE: RowMode = "on"
DEFAULT_ROADMAP_FIX_CONFLICT_SOFT_CAP: int = 2
DEFAULT_ROADMAP_FIX_CONFLICT_HARD_CAP: int = 4
DEFAULT_ROADMAP_FIX_CONFLICT_MODE: RowMode = "plan"
DEFAULT_ROADMAP_FIX_CONFLICT_TOKEN_BUDGET: int = 2_000_000
DEFAULT_ROADMAP_FIX_CONFLICT_MAX_WAIT_MINUTES: int = 360
# The most new tokens of the model fix of one run of the step fix-checks (#5971), by the owner
# direction of 2026-11-16 that gives each job a generous token limit.
DEFAULT_ROADMAP_FIX_CHECKS_TOKEN_BUDGET: int = 16_000_000
# The mode of the fix-checks unit that the watch row starts (#5027). It starts in `plan`, as each
# new row does (ADR 0021, section 8, rule 5).
DEFAULT_ROADMAP_FIX_CHECKS_MODE: RowMode = "plan"
# The longest time that a fix-checks Job waits suspended for a model place before the watch row
# deletes it (#6018): 6 hours, above the cap of 4 hours on the deadline of a running model Job, so
# a working watch row resumes each fix Job before the limit.
DEFAULT_ROADMAP_FIX_CHECKS_MAX_WAIT_MINUTES: int = 360
# The model Jobs that run at once in the cluster, for every repository together: implement, stage
# and fix-checks Jobs (#5027). ADR 0021, section 5, gives the semaphore `agent` 2 pods.
DEFAULT_ROADMAP_MODEL_JOBS: int = 2
# The bots whose issues no roadmap row takes (#6038): the bot of the Renovate App, whose Dependency
# Dashboard is a tracking issue that Renovate owns and writes again each run, so it is no work item.
DEFAULT_ROADMAP_SKIP_AUTHORS: Final[tuple[str, ...]] = (f"{CONST_RENOVATE_GITHUB_APP_SLUG}[bot]",)
# The step review (#5969): it starts in `plan`, as each new step does. A pull request gets at most
# 3 reviews (owner, 2026-11-16: "Repeat 2 or 3 times"), and one review may use as many new tokens
# as the model fix of fix-checks (owner direction of 2026-11-16: a generous token limit).
DEFAULT_ROADMAP_REVIEW_MODE: RowMode = "plan"
DEFAULT_ROADMAP_PAGES_HEALTH_MODE: RowMode = "plan"
DEFAULT_ROADMAP_REVIEW_ROUNDS: int = 3
DEFAULT_ROADMAP_REVIEW_TOKEN_BUDGET: int = 16_000_000
# The hours that the step review waits on a head whose only failed checks are of CI
# infrastructure before it leaves the pull request for a person (#6024).
DEFAULT_ROADMAP_REVIEW_INFRA_WAIT_HOURS: int = 6
# The mode of a decision point in `roadmap.decisions` (ADR 0044, #4847).
DecisionMode = Literal["off", "shadow", "rule", "on"]
DEFAULT_GH_MUTATION_MIN_INTERVAL_SECONDS: float = 1.0
DEFAULT_GH_SECONDARY_RATE_WAIT: float = 60.0
DEFAULT_GH_SECONDARY_MAX_CAP: float = 300.0
# The least a read the GitHub session retries after a 5xx waits; jittered exponential backoff is
# added to it. A server error is no rate limit, so it does not wait the secondary-limit floor.
DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS: float = 1.0
DEFAULT_GH_MAX_RATE_LIMIT_WAIT: float | None = None
# ── Kubernetes Falco Security Stream Defaults ─────────────────────────────────
DEFAULT_FALCO_NAMESPACE: str = "falco"
DEFAULT_FALCO_LABEL_SELECTOR: str = "app.kubernetes.io/name=falco"
DEFAULT_SECURITY_STREAM_DURATION_SECONDS: int = 30
DEFAULT_SECURITY_STREAM_TAIL_LINES: int = 100

# ── Threat Intelligence Distributed Caching Defaults ─────────────────────────
DEFAULT_THREAT_INTEL_CACHE_TTL_SECONDS: int = 86400  # 24 hours
DEFAULT_THREAT_INTEL_BATCH_SIZE: int = 25

# ── Kubernetes Informer & Service Defaults ───────────────────────────────────
DEFAULT_K8S_CACHE_TTL_SECONDS: float = 5.0
DEFAULT_K8S_INFORMER_RESYNC_SECONDS: float = 30.0
# Grace period granted to the informer worker thread to unwind after stop().
DEFAULT_K8S_INFORMER_STOP_TIMEOUT_SECONDS: float = 5.0
# Upper bound on cached watch objects, preventing unbounded growth on large clusters.
DEFAULT_K8S_INFORMER_CACHE_MAX_ENTRIES: int = 10000
DEFAULT_K8S_INFORMER_BACKOFF_MIN_SECONDS: float = 1.0
DEFAULT_K8S_INFORMER_BACKOFF_MAX_SECONDS: float = 60.0
DEFAULT_K8S_CONNECT_TIMEOUT_SECONDS: float = 5.0
DEFAULT_K8S_STREAM_TIMEOUT_SECONDS: float = 300.0

# ── Kubernetes Doctor Diagnostic Defaults ─────────────────────────────────────
DEFAULT_K8S_DOCTOR_LOG_TAIL_LINES: int = 20
DEFAULT_K8S_DOCTOR_STUCK_SECONDS: int = 300
DEFAULT_K8S_DOCTOR_RESTART_THRESHOLD: int = 3
DEFAULT_K8S_DOCTOR_EVENT_COUNT_THRESHOLD: int = 5
# The Gitea stack checks (#2187): the bound of one kubectl read, of one request through the
# tunnel host, and of the curl that probes the pod's egress.
DEFAULT_K8S_DOCTOR_KUBECTL_TIMEOUT_SECONDS: float = 30.0
DEFAULT_K8S_DOCTOR_HTTP_TIMEOUT_SECONDS: float = 15.0
DEFAULT_K8S_DOCTOR_EGRESS_PROBE_SECONDS: int = 5

# ── Kubernetes Local-Path Volume Move Defaults (#2186) ───────────────────────
# A plain kubectl request: a read, a patch, a create, a scale or a delete without a wait.
DEFAULT_K8S_VOLUME_MOVE_REQUEST_TIMEOUT_SECONDS: float = 120.0
# How long `kubectl wait` waits for a pod to be gone, a delete and a claim to bind, and how long
# pv-migrate waits for its pods (`--helm-timeout`).
DEFAULT_K8S_VOLUME_MOVE_WAIT_SECONDS: int = 300
# Default Kubernetes Pod `terminationGracePeriodSeconds` when omitted from a pod template.
DEFAULT_K8S_VOLUME_MOVE_POD_GRACE_SECONDS: int = 30
# Extra headroom above `terminationGracePeriodSeconds` so a draining pod finishes before wait fails.
DEFAULT_K8S_VOLUME_MOVE_GRACE_BUFFER_SECONDS: int = 30
# How long the workloads may take to be ready again after the move.
DEFAULT_K8S_VOLUME_MOVE_ROLLOUT_SECONDS: int = 600
# The bound of the pv-migrate copy, which reads every byte of the volume (#7498).
DEFAULT_K8S_VOLUME_MOVE_COPY_TIMEOUT_SECONDS: float = 3600.0
# How long a volume move waits for a sync operation of a paused Argo CD Application to end: an
# operation retries up to 5 times with a backoff of up to 3 minutes (#7464).
DEFAULT_K8S_VOLUME_MOVE_SYNC_WAIT_SECONDS: int = 600
# The characters of kubectl's error output that a failure message keeps.
DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS: int = 400
# Bounded wait and poll interval after deleting `<claim>-move` for an Immediate provisioner (#7452).
DEFAULT_K8S_VOLUME_MOVE_LATE_VOLUME_WAIT_SECONDS: float = 10.0
DEFAULT_K8S_VOLUME_MOVE_LATE_VOLUME_POLL_SECONDS: float = 1.0


# ── Dashboard TUI Defaults ──────────────────────────────────────────────────
# Retention ceiling for a streamed log view. A tail can emit hundreds of thousands
# of lines; memory is bounded by this rather than by how long the stream runs.
DEFAULT_LOG_BUFFER_MAX_LINES: int = 10000
# Lines rendered at once. Only this slice is handed to the widget per frame.
DEFAULT_LOG_VIEWPORT_LINES: int = 50
# Seconds between automatic dashboard refreshes.
DEFAULT_DASHBOARD_REFRESH_SECONDS: int = 5
# Age beyond which a domain snapshot is flagged as stale in the UI.
DEFAULT_DASHBOARD_STALE_SECONDS: float = 30.0
# Minimum seconds between log-pane redraws. A busy stream produces lines far faster than
# a terminal can usefully repaint; every line is still retained, only the drawing is
# coalesced, which is what keeps the UI thread free under load.
DEFAULT_LOG_REDRAW_INTERVAL_SECONDS: float = 0.05

# ── Telemetry Span Buffer ───────────────────────────────────────────────────
# Completed spans retained in memory for the waterfall view and offline inspection.
# Bounded so a long-running command cannot grow the buffer without limit.
DEFAULT_SPAN_BUFFER_MAX_SPANS: int = 1000

# ── Dashboard Provider Timeouts ─────────────────────────────────────────────
# Kept short: these run per refresh, and a panel that blocks is the failure the threaded
# refresh architecture exists to prevent.
DEFAULT_VALKEY_PANEL_TIMEOUT_SECONDS: float = 1.0
DEFAULT_TELEMETRY_QUERY_TIMEOUT_SECONDS: float = 3.0
# Timeout for requests proxied through the Kubernetes API server. The extra hop makes these
# a little slower than a direct call, but they must still not block a dashboard refresh.
DEFAULT_K8S_PROXY_TIMEOUT_SECONDS: float = 5.0

# ── Valkey Pipeline Batching ────────────────────────────────────────────────
# A pipeline is serialized into one buffer before it is written, so an unbounded batch
# costs memory proportional to the batch; the client sends at most this many commands per
# round trip.
DEFAULT_VALKEY_PIPELINE_CHUNK_COMMANDS: int = 1000
# How long the log consumer waits for a line before re-checking whether it should stop.
# Short enough that quitting feels immediate on a silent stream.
DEFAULT_LOG_STREAM_POLL_SECONDS: float = 0.1
# How long a compiled .gitignore is trusted before its modification time is checked again.
# Stat-ing every ignore file on every check dominated the cost of a repository walk; an
# edit is still picked up within this window.
DEFAULT_GITIGNORE_REVALIDATE_SECONDS: float = 2.0

# ── Shared HTTP Connection Pooling ──────────────────────────────────────────
# Reusing connections without a ceiling trades connection churn for descriptor exhaustion.
DEFAULT_HTTP_MAX_CONNECTIONS: int = 100
DEFAULT_HTTP_MAX_KEEPALIVE_CONNECTIONS: int = 20
# Idle connections are dropped after this long. Long enough to span a burst of agent calls,
# short enough that an endpoint restarting does not leave the pool holding dead sockets.
DEFAULT_HTTP_KEEPALIVE_EXPIRY_SECONDS: float = 30.0

# The most lines of a finding's location a session records as its cited excerpt (#950). A
# finding's range is a few lines; a model that cites a whole file should not copy it into every
# session file and dataset record.
DEFAULT_CITED_EXCERPT_MAX_LINES: Final[int] = 40

# How long a stopped background command's process group has to exit after SIGTERM before its
# remaining members get SIGKILL, and how often the group is probed meanwhile (#958).
DEFAULT_SHELL_STOP_GRACE_SECONDS: Final[float] = 3.0
DEFAULT_SHELL_STOP_POLL_SECONDS: Final[float] = 0.05

# ── Service Mode Defaults ─────────────────────────────────────────────────────
DEFAULT_SERVICE_POLL_INTERVAL_SECONDS: Final[int] = 151
# A repository with no open work polls this much less often (#3672).
DEFAULT_SERVICE_POLL_INTERVAL_IDLE_SECONDS: Final[int] = 600
# The GitHub requests the Service sends in any one hour, all repositories together (#2161). GitHub
# suspended the roadmap's former machine account at 800 to 1,700 requests an hour, so the default
# stays under that.
DEFAULT_SERVICE_GITHUB_REQUESTS_PER_HOUR: Final[int] = 500
# How many rounds in a row a roadmap job may fail before the Service stops running it until its
# input changes or its retry time comes (#2161, #4065). One failed item fails a whole stage round,
# so 3 rounds suspended the stage row 25 times in 7 days to 2026-11-11; 6 rounds of the stage row
# take about 3.7 hours (#4802).
DEFAULT_SERVICE_MAX_FAILED_ROUNDS: Final[int] = 6
# The most model calls the Service keeps in flight at once. The Service's model tier serves one
# call at a time, so one keeps a lane's call from queueing at the gateway, where a stall timer
# would refuse it, and lets it wait in the Service instead (#2564).
DEFAULT_SERVICE_MODEL_CALL_CONCURRENCY: Final[int] = 1
# The public URL of the Service webhook route, which the cluster holds and a workstation often does
# not. Row 12 of `devops repos onboard` reports this value as a person step and writes no hook, so
# the setting and that guard read one value (#7308).
DEFAULT_SERVICE_WEBHOOK_URL: Final[str] = "https://hooks.example.com/webhooks/github"

# ── AI Research Information Foraging Defaults ────────────────────────────────
DEFAULT_AI_FORAGE_MAX_NODES: Final[int] = 20
DEFAULT_AI_FORAGE_MIN_SCORE: Final[float] = 0.1
DEFAULT_AI_FORAGE_MAX_COMMITS: Final[int] = 50
DEFAULT_AI_FORAGE_FILE_READ_CAP_BYTES: Final[int] = 65536

# ── AI Research Socratic Inquiry Defaults ─────────────────────────────────────
DEFAULT_AI_SOCRATIC_MAX_PROBES: Final[int] = 5

# ── AI Research Mental Model Defaults ─────────────────────────────────────────
DEFAULT_AI_RESEARCH_DIR: Final[str] = ".data/research"

# ── AI Research Analogies Defaults ─────────────────────────────────────────────
DEFAULT_AI_ANALOGIES_MIN_SCORE: Final[float] = 0.5
DEFAULT_AI_ANALOGIES_LIMIT: Final[int] = 10

# ── Review Finding Group Model Analysis Defaults (#1147) ────────────────────
DEFAULT_ANALYSIS_ANCHOR_CONTEXT_LINES: Final[int] = 10
DEFAULT_ANALYSIS_REFERENCE_BUDGET_CHARS: Final[int] = 16000
DEFAULT_ANALYSIS_SAMPLING_SEED: Final[int] = 42

# ── Cloudflare API Retry Defaults (#1436) ─────────────────────────────────────
DEFAULT_CLOUDFLARE_MAX_RETRIES: Final[int] = 3
DEFAULT_CLOUDFLARE_RETRY_MIN_WAIT: Final[float] = 1.0
DEFAULT_CLOUDFLARE_RETRY_MAX_WAIT: Final[float] = 30.0

# ── Content Store Defaults (#4761) ───────────────────────────────────────────
DEFAULT_STORE_REGION: Final[str] = "us-east-1"
