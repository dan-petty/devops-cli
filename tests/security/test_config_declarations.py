"""Each setting is declared once, on its settings field or as a credential, and every list of
settings, variables and keyring entries is a view of that declaration (#2444)."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest

from devops_cli.config import env
from devops_cli.config.settings import Settings, dotted_get
from devops_cli.security.secrets import build_secret_registry

pytestmark = pytest.mark.usefixtures("keyring_store")

# Every variable that set a setting or a credential before the declaration moved onto the fields
# (origin/main 22654249): the option map, the variables of each credential and the spec list.
_VARIABLES_BEFORE = frozenset(
    {
        "CLOUDFLARE_API_TOKEN",
        "DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK",
        "DEVOPS_CLI_AI_API_BASE_URL",
        "DEVOPS_CLI_AI_API_KEY",
        "DEVOPS_CLI_AI_GATEWAY_URL",
        "DEVOPS_CLI_AI_MAX_RETRIES",
        "DEVOPS_CLI_AI_MODEL",
        "DEVOPS_CLI_AI_OLLAMA_MAX_PARALLEL",
        "DEVOPS_CLI_AI_OLLAMA_URLS",
        "DEVOPS_CLI_AI_PROVIDER",
        "DEVOPS_CLI_AI_RAG_ENABLED",
        "DEVOPS_CLI_AI_RAG_RERANK_CANDIDATES",  # #4972
        "DEVOPS_CLI_AI_RAG_RERANK_MODEL",  # #4972
        "DEVOPS_CLI_AI_RAG_TOP_K",
        "DEVOPS_CLI_AI_REASONING_EFFORT",
        "DEVOPS_CLI_AI_TASK_ANALYSIS_MODEL",
        "DEVOPS_CLI_AI_TASK_ANALYSIS_OLLAMA_URLS",
        "DEVOPS_CLI_AI_TASK_ANALYSIS_PROVIDER",
        "DEVOPS_CLI_AI_TASK_ANALYSIS_REASONING_EFFORT",
        "DEVOPS_CLI_AI_TASK_CHAT_MODEL",
        "DEVOPS_CLI_AI_TASK_CHAT_OLLAMA_URLS",
        "DEVOPS_CLI_AI_TASK_CHAT_PROVIDER",
        "DEVOPS_CLI_AI_TASK_CHAT_REASONING_EFFORT",
        "DEVOPS_CLI_AI_TASK_EMBEDDING_MODEL",
        "DEVOPS_CLI_AI_TASK_EMBEDDING_OLLAMA_URLS",
        "DEVOPS_CLI_AI_TASK_EMBEDDING_PROVIDER",
        "DEVOPS_CLI_AI_TASK_EMBEDDING_REASONING_EFFORT",
        "DEVOPS_CLI_AI_TASK_EMBEDDING_TIMEOUT",
        "DEVOPS_CLI_AI_TASK_METADATA_MODEL",
        "DEVOPS_CLI_AI_TASK_METADATA_OLLAMA_URLS",
        "DEVOPS_CLI_AI_TASK_METADATA_PROVIDER",
        "DEVOPS_CLI_AI_TASK_METADATA_REASONING_EFFORT",
        "DEVOPS_CLI_ARGOCD_PASSWORD",
        "DEVOPS_CLI_ARGOCD_TOKEN",
        "DEVOPS_CLI_ARGOCD_URL",
        "DEVOPS_CLI_CLOUDFLARE_ACCOUNT_ID",
        "DEVOPS_CLI_CLOUDFLARE_API_TOKEN",
        "DEVOPS_CLI_CLOUDFLARE_DOMAIN",
        "DEVOPS_CLI_CLOUDFLARE_TUNNEL",
        "DEVOPS_CLI_CLOUDFLARE_TUNNEL_TOKEN",
        "DEVOPS_CLI_CLOUDFLARE_ZONE_ID",
        "DEVOPS_CLI_CONFIG",
        "DEVOPS_CLI_DATA_ANALYSIS_DIR",
        "DEVOPS_CLI_DATA_AUDIT_LOG_PATH",
        "DEVOPS_CLI_DATA_BENCHMARKS_DIR",
        "DEVOPS_CLI_DATA_CACHE_DIR",
        "DEVOPS_CLI_DATA_DIR",
        "DEVOPS_CLI_DATA_FEEDBACK_DATASET_PATH",
        "DEVOPS_CLI_DATA_LOGS_DIR",
        "DEVOPS_CLI_DATA_MODELS_DIR",
        "DEVOPS_CLI_DATA_RAG_DIR",
        "DEVOPS_CLI_DATA_REVIEWS_DIR",
        "DEVOPS_CLI_DATA_RUNS_DIR",
        "DEVOPS_CLI_DATA_SAMPLES_DIR",
        "DEVOPS_CLI_DATA_TLS_DIR",
        "DEVOPS_CLI_FIRECRAWL_API_KEY",
        "DEVOPS_CLI_GITEA_ADMIN_PASSWORD",
        "DEVOPS_CLI_GITHUB_DEFAULT_ORG",
        "DEVOPS_CLI_GITHUB_RELEASE_APP_PRIVATE_KEY",  # #6773
        "DEVOPS_CLI_GITHUB_TEMPLATE_REPOSITORY",  # #6773
        "DEVOPS_CLI_GRAFANA_PASSWORD",
        "DEVOPS_CLI_GRAFANA_TOKEN",
        "DEVOPS_CLI_GRAFANA_URL",
        "DEVOPS_CLI_K8S_CONTEXT",
        "DEVOPS_CLI_K8S_DOMAIN",
        "DEVOPS_CLI_PROMETHEUS_URL",
        "DEVOPS_CLI_QDRANT_API_KEY",
        "DEVOPS_CLI_QDRANT_COLLECTION_PREFIX",
        "DEVOPS_CLI_QDRANT_READ_ONLY_API_KEY",  # #3823
        "DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET",  # #4417
        "DEVOPS_CLI_QDRANT_TIMEOUT",
        "DEVOPS_CLI_QDRANT_URL",
        "DEVOPS_CLI_REPOS_BASE_DIR",
        "DEVOPS_CLI_SERVICE_GITHUB_APP_APP_ID",
        "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY",
        "DEVOPS_CLI_SERVICE_GITHUB_APP_SLUG",
        "DEVOPS_CLI_SERVICE_POLL_INTERVAL_SECONDS",
        "DEVOPS_CLI_SERVICE_REPOS",
        "DEVOPS_CLI_SSH_KEY_DIR",
        "DEVOPS_CLI_SSH_KEY_PREFIX",
        "DEVOPS_CLI_SSH_ROTATION_DAYS",
        "DEVOPS_CLI_TELEMETRY_ENABLED",
        "DEVOPS_CLI_TELEMETRY_ENDPOINT",
        "DEVOPS_CLI_TELEMETRY_LOGFIRE_TOKEN",
        "DEVOPS_CLI_VALKEY_PASSWORD",
        "DEVOPS_CLI_VALKEY_TIMEOUT",
        "DEVOPS_CLI_VALKEY_URL",
        "DEVOPS_CLI_WORKSPACE_FILE",
        "FIRECRAWL_API_KEY",
        "LOGFIRE_TOKEN",
        "OTEL_EXPORTER_OTLP_ENDPOINT",
    }
)

# The options that had no variable before, and that code reads: each now has one by the rule.
_VARIABLES_ADDED = frozenset(
    {
        "DEVOPS_CLI_AI_HARDWARE_COST_USD",
        "DEVOPS_CLI_AI_REFERENCE_EMBEDDING_MODEL",
        "DEVOPS_CLI_AI_REFERENCE_MODEL",
        "DEVOPS_CLI_AI_REFERENCE_PROVIDER",
        "DEVOPS_CLI_CLOUDFLARE_ACCESS_ALLOWED_EMAILS",
        "DEVOPS_CLI_CLOUDFLARE_ACCESS_BYPASS_IPS",
        "DEVOPS_CLI_CLOUDFLARE_ACCESS_PUBLIC_IP_BYPASS",
        "DEVOPS_CLI_CLOUDFLARE_PUBLIC_IP_BYPASS",
        "DEVOPS_CLI_SANDBOX_EXCLUDE_HOME_DIR",
        "DEVOPS_CLI_TELEMETRY_CAPTURE_LLM_CONTENT",
        "DEVOPS_CLI_TELEMETRY_USAGE_LEDGER",
    }
)

# Settings added after the declaration moved onto the fields: each has its variable by the rule.
_VARIABLES_OF_LATER_SETTINGS = frozenset(
    {
        "DEVOPS_CLI_GITEA_URL",  # #1090
        "DEVOPS_CLI_EGRESS_PROXY_URL",  # #11328
        "DEVOPS_CLI_GITHUB_LEAF_REPOSITORIES",  # #10498
        "DEVOPS_CLI_ARGOCD_MCP_TOKEN",  # #9750
        "DEVOPS_CLI_GRAFANA_MCP_TOKEN",  # #9750
        "DEVOPS_CLI_SERVICE_GITHUB_APP_INSTALLATION_IDS",  # #5327
        "DEVOPS_CLI_GITEA_USERNAME",  # #1090
        "DEVOPS_CLI_GITEA_GITHUB_BRANCHES",  # #1090
        "DEVOPS_CLI_GITEA_EXTRA_CHECKOUTS",  # #1090
        "DEVOPS_CLI_GITEA_TOKEN",  # #1090
        "DEVOPS_CLI_GITEA_ARGOCD_USERNAME",  # #1082
        "DEVOPS_CLI_GITEA_ARGOCD_TOKEN",  # #1082
        "DEVOPS_CLI_GITEA_GATE_TOKEN",  # #9756
        "DEVOPS_CLI_K8S_TUNNEL_HOST",  # #1641
        "DEVOPS_CLI_K8S_VOLUME_MOVE_COPY_TIMEOUT_SECONDS",  # #7532
        "DEVOPS_CLI_INFRA_PLAN_MAX_AGE_HOURS",  # #5121
        "DEVOPS_CLI_INFRA_DRAIN_TIMEOUT_SECONDS",  # #5121
        "DEVOPS_CLI_INFRA_NODE_READY_TIMEOUT_SECONDS",  # #5121
        "DEVOPS_CLI_ROADMAP_MCP_TIMEOUT_SECONDS",  # #3221
        "DEVOPS_CLI_ROADMAP_RESEARCH_MAX_CALLS_PER_RUN",  # #3915
        "DEVOPS_CLI_ROADMAP_RESEARCH_ANSWER_EXPIRY_DAYS",  # #3915
        "DEVOPS_CLI_ROADMAP_STAGE_TIME_BUDGET_SECONDS",  # #5483
        "DEVOPS_CLI_SERVICE_GITHUB_CONTENT_REQUESTS_PER_HOUR",  # #4563
        "DEVOPS_CLI_SERVICE_GITHUB_CONTENT_REQUESTS_PER_MINUTE",  # #4563
        "DEVOPS_CLI_ROADMAP_STAGE_JOB",  # #5483
        "DEVOPS_CLI_ROADMAP_STAGE_JOB_DEADLINE",  # #5483
        "DEVOPS_CLI_ROADMAP_STAGE_JOBS",  # #4559
        "DEVOPS_CLI_ROADMAP_STAGE_ENGINE",  # #7269
        "DEVOPS_CLI_ROADMAP_STAGE_ENGINE_SHARE",  # #7269
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_MAX_PARALLEL_JOBS",  # #3064
        "DEVOPS_CLI_ROADMAP_STAGE_PLAN_DEFECT_LIMIT",  # #5440
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_MAX_REQUESTS",  # #5440
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_MAX_TOOL_CALLS",  # #5440
        # #5440
        # #3244
        # #5440
        # #5440
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_FILTER",  # #7975
        "DEVOPS_CLI_ROADMAP_INTAKE_INTERVAL_MINUTES",  # #5470
        "DEVOPS_CLI_ROADMAP_INTAKE_BACKLOG_INTERVAL_MINUTES",  # #5470
        "DEVOPS_CLI_ROADMAP_INTAKE_BACKLOG_THRESHOLD",  # #5470
        "DEVOPS_CLI_ROADMAP_STAGE_INTERVAL_MINUTES",  # #5470
        "DEVOPS_CLI_ROADMAP_STAGE_BACKLOG_INTERVAL_MINUTES",  # #5470
        "DEVOPS_CLI_ROADMAP_STAGE_BACKLOG_THRESHOLD",  # #5470
        "DEVOPS_CLI_ROADMAP_FIX_CONFLICT_INTERVAL_MINUTES",  # #5019
        "DEVOPS_CLI_ROADMAP_FIX_CONFLICT_BACKLOG_INTERVAL_MINUTES",  # #5019
        "DEVOPS_CLI_ROADMAP_FIX_CONFLICT_BACKLOG_THRESHOLD",  # #5019
        "DEVOPS_CLI_ROADMAP_FIX_CONFLICT_MODE",  # #5028
        "DEVOPS_CLI_ROADMAP_FIX_CONFLICT_TIER1_MODE",  # #5019
        "DEVOPS_CLI_ROADMAP_FIX_CONFLICT_SOFT_CAP_ROUNDS",  # #5019
        "DEVOPS_CLI_ROADMAP_FIX_CONFLICT_HARD_CAP_ROUNDS",  # #5019
        "DEVOPS_CLI_ROADMAP_FIX_CONFLICT_TOKEN_BUDGET",  # #5028
        "DEVOPS_CLI_ROADMAP_FIX_CONFLICT_MAX_WAIT_MINUTES",  # #5028
        "DEVOPS_CLI_ROADMAP_REFINE_INTERVAL_MINUTES",  # #5470
        "DEVOPS_CLI_ROADMAP_REFINE_MAX_TRIES",  # #9116
        "DEVOPS_CLI_ROADMAP_REFINE_BRANCH_RUNS",  # #5533
        "DEVOPS_CLI_ROADMAP_REFINE_BACKLOG_INTERVAL_MINUTES",  # #5470
        "DEVOPS_CLI_ROADMAP_REFINE_BACKLOG_THRESHOLD",  # #5470
        "DEVOPS_CLI_ROADMAP_ALTERNATIVES_INTERVAL_MINUTES",  # #5470
        "DEVOPS_CLI_ROADMAP_ALTERNATIVES_BACKLOG_INTERVAL_MINUTES",  # #5470
        "DEVOPS_CLI_ROADMAP_ALTERNATIVES_BACKLOG_THRESHOLD",  # #5470
        "DEVOPS_CLI_ROADMAP_ALTERNATIVES_REFERENCES",  # #4672
        "DEVOPS_CLI_ROADMAP_ALTERNATIVES_REFERENCES_MCP_URL",  # #4672
        "DEVOPS_CLI_ROADMAP_ALTERNATIVES_ADR_CONFLICTS",  # #5514
        "DEVOPS_CLI_ROADMAP_BRAIN_DIGEST",  # #4682
        "DEVOPS_CLI_ROADMAP_BRAIN_DECISION_K",  # #9698
        "DEVOPS_CLI_ROADMAP_BRAIN_MODE",  # #4687
        "DEVOPS_CLI_ROADMAP_BRAIN_JOB_DIGEST_MAX_TOKENS",  # #9695
        "DEVOPS_CLI_ROADMAP_BRAIN_JOB_HOLDOUT_PERCENT",  # #9695
        "DEVOPS_CLI_ROADMAP_BRAIN_JOB_PREPARE_SECONDS",  # #9695
        "DEVOPS_CLI_ROADMAP_BRAIN_JOB_PUBLISH_SECONDS",  # #9695
        "DEVOPS_CLI_ROADMAP_BRAIN_DAILY_CAP_USD",  # #4687
        "DEVOPS_CLI_AI_TASK_BRAIN_REVIEW_CONTEXT_WINDOW",  # #11723
        "DEVOPS_CLI_AI_TASK_BRAIN_REVIEW_MAX_TOKENS",  # #11723
        "DEVOPS_CLI_AI_TASK_BRAIN_REVIEW_MODEL",  # #11723
        "DEVOPS_CLI_AI_TASK_BRAIN_REVIEW_OLLAMA_URLS",  # #11723
        "DEVOPS_CLI_AI_TASK_BRAIN_REVIEW_PROVIDER",  # #11723
        "DEVOPS_CLI_AI_TASK_BRAIN_REVIEW_REASONING_EFFORT",  # #11723
        "DEVOPS_CLI_AI_DECISION_MODEL",  # #4397
        "DEVOPS_CLI_AI_REQUEST_TIMEOUT_SECONDS",  # #5965
        "DEVOPS_CLI_ROADMAP_DECISIONS",  # #4397
        "DEVOPS_CLI_ROADMAP_ALTERNATIVES_EVALUATE",  # #5525
        "DEVOPS_CLI_ROADMAP_ALTERNATIVES_EVALUATE_SAMPLE",  # #5525
        "DEVOPS_CLI_ROADMAP_FIX_CHECKS_EVALUATE",  # #5525
        "DEVOPS_CLI_ROADMAP_FIX_CHECKS_EVALUATE_SAMPLE",  # #5525
        "DEVOPS_CLI_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS",  # #9492
        "DEVOPS_CLI_ROADMAP_FIX_CONFLICT_EVALUATE",  # #5525
        "DEVOPS_CLI_ROADMAP_FIX_CONFLICT_EVALUATE_SAMPLE",  # #5525
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_EVALUATE",  # #5525
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_EVALUATE_SAMPLE",  # #5525
        "DEVOPS_CLI_ROADMAP_INTAKE_EVALUATE",  # #5525
        "DEVOPS_CLI_ROADMAP_INTAKE_EVALUATE_SAMPLE",  # #5525
        "DEVOPS_CLI_ROADMAP_REFINE_EVALUATE",  # #5525
        "DEVOPS_CLI_ROADMAP_REFINE_EVALUATE_SAMPLE",  # #5525
        "DEVOPS_CLI_ROADMAP_RESOLVE_EVALUATE",  # #5525
        "DEVOPS_CLI_ROADMAP_RESOLVE_EVALUATE_SAMPLE",  # #5525
        "DEVOPS_CLI_ROADMAP_REVIEW_EVALUATE",  # #5525
        "DEVOPS_CLI_ROADMAP_REVIEW_EVALUATE_SAMPLE",  # #5525
        "DEVOPS_CLI_ROADMAP_STAGE_EVALUATE",  # #5525
        "DEVOPS_CLI_ROADMAP_STAGE_EVALUATE_SAMPLE",  # #5525
        # #3221
        "DEVOPS_CLI_LOKI_URL",  # #2651
        "DEVOPS_CLI_ARGOCD_GITHUB_APP_ID",  # #2000
        "DEVOPS_CLI_ARGOCD_GITHUB_APP_INSTALLATION_ID",  # #2000
        "DEVOPS_CLI_ARGOCD_GITHUB_APP_PRIVATE_KEY",  # #2000
        "DEVOPS_CLI_SERVICE_MODEL_CALL_CONCURRENCY",  # #2564
        "DEVOPS_CLI_SERVICE_MODEL_CALL_CONCURRENCY_HOSTED",  # #9272
        "DEVOPS_CLI_SERVICE_MODEL_CALL_SLOT_TIMEOUT_SECONDS",  # #9272
        "DEVOPS_CLI_SERVICE_API_TOKENS",  # #4586
        "DEVOPS_CLI_ARTIFACTS_ENABLED",  # #10725
        "DEVOPS_CLI_ARTIFACTS_JOBS",  # #10725
        "DEVOPS_CLI_ARTIFACTS_MAX_BYTES",  # #10725
        "DEVOPS_CLI_SERVICE_MAX_FAILED_ROUNDS",  # #4802
        "DEVOPS_CLI_SERVICE_POLL_INTERVAL_IDLE_SECONDS",  # #3672
        "DEVOPS_CLI_SERVICE_WEBHOOK_URL",  # #3772
        "DEVOPS_CLI_SEARCH_LANGUAGE",  # #3925
        "DEVOPS_CLI_SEARCH_PROVIDERS",  # #3925
        "DEVOPS_CLI_SEARCH_SEARXNG_URL",  # #3927
        "DEVOPS_CLI_ROADMAP_STAGE_PLANNED_LIMIT",  # #3487
        "DEVOPS_CLI_AI_TASK_STAGE_MODEL",  # #3207
        "DEVOPS_CLI_AI_TASK_STAGE_OLLAMA_URLS",  # #3207
        "DEVOPS_CLI_AI_TASK_STAGE_PROVIDER",  # #3207
        "DEVOPS_CLI_AI_TASK_STAGE_REASONING_EFFORT",  # #3207
        "DEVOPS_CLI_AI_TASK_ANALYSIS_CONTEXT_WINDOW",  # #4225
        "DEVOPS_CLI_AI_TASK_ANALYSIS_MAX_TOKENS",  # #4225
        "DEVOPS_CLI_AI_TASK_STAGE_CONTEXT_WINDOW",  # #4225
        "DEVOPS_CLI_AI_TASK_STAGE_MAX_TOKENS",  # #4225
        "DEVOPS_CLI_AI_TASK_VERIFICATION_CONTEXT_WINDOW",  # #4225
        "DEVOPS_CLI_AI_TASK_VERIFICATION_MAX_TOKENS",  # #4225
        "DEVOPS_CLI_AI_TASK_INTAKE_PROVIDER",  # #5903
        "DEVOPS_CLI_AI_TASK_INTAKE_MODEL",  # #5903
        "DEVOPS_CLI_AI_TASK_INTAKE_REASONING_EFFORT",  # #5903
        "DEVOPS_CLI_AI_TASK_INTAKE_OLLAMA_URLS",  # #5903
        "DEVOPS_CLI_AI_TASK_INTAKE_CONTEXT_WINDOW",  # #5903
        "DEVOPS_CLI_AI_TASK_INTAKE_MAX_TOKENS",  # #5903
        "DEVOPS_CLI_AI_TASK_REFINE_PROVIDER",  # #5903
        "DEVOPS_CLI_AI_TASK_REFINE_MODEL",  # #5903
        "DEVOPS_CLI_AI_TASK_REFINE_REASONING_EFFORT",  # #5903
        "DEVOPS_CLI_AI_TASK_REFINE_OLLAMA_URLS",  # #5903
        "DEVOPS_CLI_AI_TASK_REFINE_CONTEXT_WINDOW",  # #5903
        "DEVOPS_CLI_AI_TASK_REFINE_MAX_TOKENS",  # #5903
        "DEVOPS_CLI_AI_TASK_REFINE_REVIEW_PROVIDER",  # #5903
        "DEVOPS_CLI_AI_TASK_REFINE_REVIEW_MODEL",  # #5903
        "DEVOPS_CLI_AI_TASK_REFINE_REVIEW_REASONING_EFFORT",  # #5903
        "DEVOPS_CLI_AI_TASK_REFINE_REVIEW_OLLAMA_URLS",  # #5903
        "DEVOPS_CLI_AI_TASK_REFINE_REVIEW_CONTEXT_WINDOW",  # #5903
        "DEVOPS_CLI_AI_TASK_REFINE_REVIEW_MAX_TOKENS",  # #5903
        "DEVOPS_CLI_AI_TASK_ALTERNATIVES_PROVIDER",  # #5903
        "DEVOPS_CLI_AI_TASK_ALTERNATIVES_MODEL",  # #5903
        "DEVOPS_CLI_AI_TASK_ALTERNATIVES_REASONING_EFFORT",  # #5903
        "DEVOPS_CLI_AI_TASK_ALTERNATIVES_OLLAMA_URLS",  # #5903
        "DEVOPS_CLI_AI_TASK_ALTERNATIVES_CONTEXT_WINDOW",  # #5903
        "DEVOPS_CLI_AI_TASK_ALTERNATIVES_MAX_TOKENS",  # #5903
        "DEVOPS_CLI_AI_TASK_CONSOLIDATE_PROVIDER",  # #5903
        "DEVOPS_CLI_AI_TASK_CONSOLIDATE_MODEL",  # #5903
        "DEVOPS_CLI_AI_TASK_CONSOLIDATE_REASONING_EFFORT",  # #5903
        "DEVOPS_CLI_AI_TASK_CONSOLIDATE_OLLAMA_URLS",  # #5903
        "DEVOPS_CLI_AI_TASK_CONSOLIDATE_CONTEXT_WINDOW",  # #5903
        "DEVOPS_CLI_AI_TASK_CONSOLIDATE_MAX_TOKENS",  # #5903
        # #5903
        # #5903
        # #5903
        # #5903
        # #5903
        # #5903
        "DEVOPS_CLI_AI_TASK_FIX_CHECKS_PROVIDER",  # #5971
        "DEVOPS_CLI_AI_TASK_FIX_CHECKS_MODEL",  # #5971
        "DEVOPS_CLI_AI_TASK_FIX_CHECKS_REASONING_EFFORT",  # #5971
        "DEVOPS_CLI_AI_TASK_FIX_CHECKS_OLLAMA_URLS",  # #5971
        "DEVOPS_CLI_AI_TASK_FIX_CHECKS_CONTEXT_WINDOW",  # #5971
        "DEVOPS_CLI_AI_TASK_FIX_CHECKS_MAX_TOKENS",  # #5971
        # #5971
        "DEVOPS_CLI_ROADMAP_FIX_CHECKS_MODE",  # #5027
        "DEVOPS_CLI_ROADMAP_MODEL_JOBS",  # #5027
        "DEVOPS_CLI_ROADMAP_SKIP_AUTHORS",  # #6038
        "DEVOPS_CLI_ROADMAP_FIX_CHECKS_MAX_WAIT_MINUTES",  # #6018
        "DEVOPS_CLI_ROADMAP_OPEN_MODE",  # #5974
        "DEVOPS_CLI_ROADMAP_OPEN_INTERVAL_MINUTES",  # #5974
        "DEVOPS_CLI_ROADMAP_OPEN_BACKLOG_INTERVAL_MINUTES",  # #5974
        "DEVOPS_CLI_ROADMAP_OPEN_BACKLOG_THRESHOLD",  # #5974
        "DEVOPS_CLI_AI_TASK_REVIEW_PROVIDER",  # #5969
        "DEVOPS_CLI_AI_TASK_REVIEW_MODEL",  # #5969
        "DEVOPS_CLI_AI_TASK_REVIEW_REASONING_EFFORT",  # #5969
        "DEVOPS_CLI_AI_TASK_REVIEW_OLLAMA_URLS",  # #5969
        "DEVOPS_CLI_AI_TASK_REVIEW_CONTEXT_WINDOW",  # #5969
        "DEVOPS_CLI_AI_TASK_REVIEW_MAX_TOKENS",  # #5969
        "DEVOPS_CLI_AI_TASK_REVIEW_DEFECTS_PROVIDER",  # #5521
        "DEVOPS_CLI_AI_TASK_REVIEW_DEFECTS_MODEL",  # #5521
        "DEVOPS_CLI_AI_TASK_REVIEW_DEFECTS_REASONING_EFFORT",  # #5521
        "DEVOPS_CLI_AI_TASK_REVIEW_DEFECTS_OLLAMA_URLS",  # #5521
        "DEVOPS_CLI_AI_TASK_REVIEW_DEFECTS_CONTEXT_WINDOW",  # #5521
        "DEVOPS_CLI_AI_TASK_REVIEW_DEFECTS_MAX_TOKENS",  # #5521
        "DEVOPS_CLI_ROADMAP_REVIEW_MODE",  # #5969
        "DEVOPS_CLI_ROADMAP_REVIEW_ROUNDS",  # #5969
        "DEVOPS_CLI_ROADMAP_REVIEW_TOKEN_BUDGET",  # #5969
        "DEVOPS_CLI_ROADMAP_REVIEW_TOOLSET",  # #3244
        "DEVOPS_CLI_ROADMAP_REVIEW_INFRA_WAIT_HOURS",  # #6024
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER",  # #2665
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_BRANCH_RUNS",  # #5533
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_INTERVAL_MINUTES",  # #9204
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_BACKLOG_INTERVAL_MINUTES",  # #9204
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_BACKLOG_THRESHOLD",  # #9204
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_REPAIR_ROUNDS",  # #3043
        # #3053
        # #4394
        # #3053
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_STEP_TIME_LIMIT_SECONDS",  # #3053
        # #3053
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_CONTINUATIONS_PER_ITEM",  # #3721
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_EFFORT",  # #3385
        # #3060
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_REQUEST_TIMEOUT_SECONDS",  # #3206
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_COMMAND_TIMEOUT_SECONDS",  # #3206
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_DEADLINE_STALL_SECONDS",  # #3063
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_DEADLINE_EXTENSION_SECONDS",  # #3063
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_DEADLINE_CEILING_SECONDS",  # #3063
        "DEVOPS_CLI_ROADMAP_STAGE_FILTER",  # #2659
        "DEVOPS_CLI_ROADMAP_STAGE_LIMIT",  # #2659
        "DEVOPS_CLI_ROADMAP_STAGE_BRANCH_RUNS",  # #5533
        "DEVOPS_CLI_ROADMAP_STALL_HOURS",  # #5495
        "DEVOPS_CLI_ROADMAP_VERDICT_PARTIAL_SCORE",  # #5968
        "DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY",  # #2667
        "DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK",  # #6783, #6888
        "DEVOPS_CLI_SERVICE_GITHUB_REQUESTS_PER_HOUR",  # #2755
        "DEVOPS_CLI_MATTERMOST_ALERTS_HOOK",  # #1392
        "DEVOPS_CLI_MATTERMOST_DEPLOYS_HOOK",  # #1393
        "DEVOPS_CLI_MCP_TOKEN",  # #3219
        "DEVOPS_CLI_MCP_STAGE_TOKEN",  # #3221
        "DEVOPS_CLI_MCP_IMPLEMENT_TOKEN",  # #3221
        "DEVOPS_CLI_GEMINI_API_KEY",  # #3113
        "DEVOPS_CLI_ANTHROPIC_API_KEY",  # #3113
        "DEVOPS_CLI_OPENROUTER_API_KEY",  # #3144
        "DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY",  # #8342
        "DEVOPS_CLI_BROWSER_URL",  # #8050
        "DEVOPS_CLI_ARGOCD_ROOT_APPLICATIONS",  # #5131
        "DEVOPS_CLI_GITEA_APPLICATIONS",  # #5131
        "DEVOPS_CLI_MATTERMOST_TEAM",  # #5131
        "DEVOPS_CLI_CLOUDFLARE_ACCESS_APPLICATION_NAME",  # #5131
        "DEVOPS_CLI_CLOUDFLARE_ACCESS_ALLOW_POLICY_NAME",  # #5131
        "DEVOPS_CLI_CLOUDFLARE_ACCESS_BYPASS_POLICY_NAME",  # #5131
        "OTEL_METRIC_EXPORT_INTERVAL",  # #5916, OpenTelemetry's own variable, listed with no option
        "OTEL_SDK_DISABLED",  # #10392, OpenTelemetry's own variable, listed with no option
        "DEVOPS_CLI_RENOVATE_GITHUB_APP_ID",  # #4897
        "DEVOPS_CLI_RENOVATE_GITHUB_APP_INSTALLATION_ID",  # #4897
        "DEVOPS_CLI_RENOVATE_GITHUB_APP_PRIVATE_KEY",  # #4897
        "DEVOPS_CLI_AI_EMBEDDING_OLLAMA_URLS",  # #3574
        "DEVOPS_CLI_ROADMAP_PROJECT_REVIEW_NAMESPACES",  # #6615
        "DEVOPS_CLI_RESEARCH_JUDGE_RECORD_LIMIT",  # #3909
        "DEVOPS_CLI_RESEARCH_JUDGE_DAILY_TOKEN_LIMIT",  # #3909
        "DEVOPS_CLI_VALKEY_USER",  # #4704
        "DEVOPS_CLI_STORE_S3_ENDPOINT",  # #4761
        "DEVOPS_CLI_STORE_WEB_BASE_URL",  # #4761
        "DEVOPS_CLI_STORE_REGION",  # #4761
        "DEVOPS_CLI_STORE_ACCESS_KEY_ID",  # #4761
        "DEVOPS_CLI_STORE_SECRET_ACCESS_KEY",  # #4761
        "DEVOPS_CLI_DEVCONTAINER_BACKUP_REPOSITORY",  # #11581
        "DEVOPS_CLI_DEVCONTAINER_BACKUP_PASSWORD",  # #11581
        "DEVOPS_CLI_DEVCONTAINER_BACKUP_ACCESS_KEY_ID",  # #11581
        "DEVOPS_CLI_DEVCONTAINER_BACKUP_SECRET_ACCESS_KEY",  # #11581
        "DEVOPS_CLI_STORE_REQUEST_TIMEOUT_SECONDS",  # #4733
        "DEVOPS_CLI_TF_GITHUB_READER_APP_ID",  # #5320
        "DEVOPS_CLI_TF_GITHUB_READER_INSTALLATION_ID",  # #5320
        "DEVOPS_CLI_TF_GITHUB_READER_PRIVATE_KEY",  # #5320
        "DEVOPS_CLI_ROADMAP_STATE_URL",  # #7294
        "DEVOPS_CLI_ROADMAP_STATE_USER",  # #7294
        "DEVOPS_CLI_ROADMAP_STATE_PASSWORD",  # #7294
        "DEVOPS_CLI_ROADMAP_STATE_SWEEP_PASSWORD",  # #9468
        "DEVOPS_CLI_ROADMAP_STATE_METRICS_PASSWORD",  # #9468
        "DEVOPS_CLI_ROADMAP_STATE_BRAIN_PASSWORD",  # #11622
        "DEVOPS_CLI_AI_GATEWAY_CONCURRENCY",  # #11622
        "DEVOPS_CLI_INFRA_SSH_PRIVATE_KEY",  # #7428
        "DEVOPS_CLI_HEALTHCHECKS_PING_URL",  # #4999
        "DEVOPS_CLI_ROADMAP_PROJECT_REVIEW_INCIDENT_TRIGGERS_BURN_RATE",  # #4714
        "DEVOPS_CLI_ROADMAP_PROJECT_REVIEW_INCIDENT_TRIGGERS_BURN_RATE_HOURS",  # #4714
        "DEVOPS_CLI_ROADMAP_PROJECT_REVIEW_INCIDENT_TRIGGERS_MIN_EVENTS",  # #4714
        "DEVOPS_CLI_ROADMAP_PROJECT_REVIEW_INCIDENT_TRIGGERS_BUDGET_USED_PERCENT",  # #4714
        "DEVOPS_CLI_ROADMAP_PROJECT_REVIEW_INCIDENT_TRIGGERS_CRITICAL_ALERT_MINUTES",  # #4714
        "DEVOPS_CLI_ROADMAP_PROJECT_REVIEW_INCIDENT_TRIGGERS_REVERT_ON_MAIN",  # #4714
        "DEVOPS_CLI_AI_TASK_COMPOSE_PROVIDER",  # #4894
        "DEVOPS_CLI_AI_TASK_COMPOSE_MODEL",  # #4894
        "DEVOPS_CLI_AI_TASK_COMPOSE_REASONING_EFFORT",  # #4894
        "DEVOPS_CLI_AI_TASK_COMPOSE_OLLAMA_URLS",  # #4894
        "DEVOPS_CLI_ROADMAP_PAGES_HEALTH_MODE",  # #5154
        "DEVOPS_CLI_ROADMAP_DOCS_AUDIT_MODE",  # #5155
        "DEVOPS_CLI_ROADMAP_DOCS_AUDIT_PROSE_CLAIM_LIMIT",  # #8648
        "DEVOPS_CLI_ROADMAP_USAGE_ERRORS_MODE",  # #8887
        "DEVOPS_CLI_ROADMAP_TASK_MODE",  # #10748
        "DEVOPS_CLI_ROADMAP_TASK_TOKEN_BUDGET",  # #10748
        "DEVOPS_CLI_ROADMAP_TASK_TIME_LIMIT_MINUTES",  # #10748
        "DEVOPS_CLI_ROADMAP_TASK_READ_MAX_CHARS",  # #10768
        "DEVOPS_CLI_ROADMAP_TASK_MAX_ACTIONS",  # #10747
        "DEVOPS_CLI_ROADMAP_TASK_PAGE_FETCH_MAX",  # #12081
        "DEVOPS_CLI_ROADMAP_TASK_MAX_SEARCH_QUERIES",  # #12081
        "DEVOPS_CLI_ROADMAP_TASK_ALERTS_MODE",  # #12183
        "DEVOPS_CLI_ROADMAP_TASK_ALERTS_TOKEN_BUDGET",  # #12183
        "DEVOPS_CLI_ROADMAP_TASK_ALERTS_TIME_LIMIT_MINUTES",  # #12183
        "DEVOPS_CLI_ROADMAP_TASK_ALERTS_MAX_RUNS_PER_DAY",  # #12183
        "DEVOPS_CLI_ROADMAP_RENOVATE_REPAIR_MODE",  # #12236
        "DEVOPS_CLI_ROADMAP_RENOVATE_REPAIR_WAIT_HOURS",  # #12236
        "DEVOPS_CLI_ROADMAP_RENOVATE_REPAIR_MAX_PER_DAY",  # #12236
        "DEVOPS_CLI_ROADMAP_RENOVATE_REPAIR_MAX_OPEN",  # #12236
        "DEVOPS_CLI_RESEARCH_MAX_REQUESTS_PER_SWEEP",  # #3907
        "DEVOPS_CLI_RESEARCH_MAX_CANDIDATES_PER_SWEEP",  # #3908
        "DEVOPS_CLI_CONFIG_OVERRIDE",  # #7821
        "DEVOPS_CLI_ROADMAP_INCIDENT_ALERTMANAGER_URL",  # #5477
        "DEVOPS_CLI_ROADMAP_INCIDENT_BACKLOG_INTERVAL_MINUTES",  # #5477
        "DEVOPS_CLI_ROADMAP_INCIDENT_BACKLOG_THRESHOLD",  # #5477
        "DEVOPS_CLI_ROADMAP_INCIDENT_COMMANDER",  # #9469
        "DEVOPS_CLI_ROADMAP_INCIDENT_ENV_TREE_REPO",  # #5477
        "DEVOPS_CLI_ROADMAP_INCIDENT_ISSUE_REPO",  # #11281
        "DEVOPS_CLI_ROADMAP_INCIDENT_INTERVAL_MINUTES",  # #5477
        "DEVOPS_CLI_ROADMAP_INCIDENT_MODE",  # #5477
        "DEVOPS_CLI_ROADMAP_INCIDENT_TRIGGERS_BUDGET_USED_PERCENT",  # #5477
        "DEVOPS_CLI_ROADMAP_INCIDENT_TRIGGERS_BURN_RATE",  # #5477
        "DEVOPS_CLI_ROADMAP_INCIDENT_TRIGGERS_BURN_RATE_HOURS",  # #5477
        "DEVOPS_CLI_ROADMAP_INCIDENT_TRIGGERS_CRITICAL_ALERT_MINUTES",  # #5477
        "DEVOPS_CLI_ROADMAP_INCIDENT_TRIGGERS_MIN_EVENTS",  # #5477
        "DEVOPS_CLI_ROADMAP_INCIDENT_TRIGGERS_RED_REQUIRED_CHECK",  # #5477
        "DEVOPS_CLI_ROADMAP_INCIDENT_TRIGGERS_REVERT_ON_MAIN",  # #5477
        "DEVOPS_CLI_ROADMAP_INCIDENT_TRIGGERS_WARNING_ALERT_MINUTES",  # #8872
        "DEVOPS_CLI_ROADMAP_RESOLVE_MAX_QUESTIONS",  # #4808
        "DEVOPS_CLI_ROADMAP_RESOLVE_MAX_TOOL_CALLS",  # #4808
        "DEVOPS_CLI_ROADMAP_RESOLVE_MAX_TOKENS",  # #4808
        "DEVOPS_CLI_ROADMAP_RESOLVE_RUN_CAP_USD",  # #4808
        "DEVOPS_CLI_ROADMAP_RESOLVE_MODE",  # #4809
        "DEVOPS_CLI_ROADMAP_SPLIT_MODE",  # #8629
        "DEVOPS_CLI_ROADMAP_RESOLVE_GITHUB_TOKEN_FILE",  # #8884
        "DEVOPS_CLI_ROADMAP_RESOLVE_LIMIT",  # #4809
        "DEVOPS_CLI_ROADMAP_GRADE_CHECK_MODE",  # #5173
        "DEVOPS_CLI_ROADMAP_RELEASE_CHECK_MODE",  # #12179
        "DEVOPS_CLI_ROADMAP_RELEASE_CHECK_MAX_ERROR_LINES",  # #12179
        "DEVOPS_CLI_AI_TASK_PROJECT_REVIEW_PROVIDER",  # #4726
        "DEVOPS_CLI_AI_TASK_PROJECT_REVIEW_MODEL",  # #4726
        "DEVOPS_CLI_AI_TASK_PROJECT_REVIEW_REASONING_EFFORT",  # #4726
        "DEVOPS_CLI_AI_TASK_PROJECT_REVIEW_OLLAMA_URLS",  # #4726
        "DEVOPS_CLI_AI_TASK_PROJECT_REVIEW_CONTEXT_WINDOW",  # #4726
        "DEVOPS_CLI_AI_TASK_PROJECT_REVIEW_MAX_TOKENS",  # #4726
        "DEVOPS_CLI_AI_TASK_TASK_PROVIDER",  # #11368
        "DEVOPS_CLI_AI_TASK_TASK_MODEL",  # #11368
        "DEVOPS_CLI_AI_TASK_TASK_REASONING_EFFORT",  # #11368
        "DEVOPS_CLI_AI_TASK_TASK_OLLAMA_URLS",  # #11368
        "DEVOPS_CLI_AI_TASK_TASK_CONTEXT_WINDOW",  # #11368
        "DEVOPS_CLI_AI_TASK_TASK_MAX_TOKENS",  # #11368
        "DEVOPS_CLI_ROADMAP_PROJECT_REVIEW_JOB_DEADLINE_SECONDS",  # #4726
        "DEVOPS_CLI_ROADMAP_PROJECT_REVIEW_NARRATIVE_MAX_COST_USD",  # #4726
        "DEVOPS_CLI_ROADMAP_PROJECT_REVIEW_DUE_LIMIT",  # #4736
        "DEVOPS_CLI_ROADMAP_PROJECT_REVIEW_REVIEW_TIMEOUT_SECONDS",  # #4736
        "DEVOPS_CLI_ROADMAP_MODEL_TRIALS",  # #5177
        "DEVOPS_CLI_ROADMAP_PREMISE_MODE",  # #5508
        "DEVOPS_CLI_ROADMAP_INTAKE_CALL_TIMEOUT_S",  # #8395
        "DEVOPS_CLI_ROADMAP_INTAKE_MAX_ATTEMPTS",  # #8395
        "DEVOPS_CLI_ROADMAP_INTAKE_BACKOFF_S",  # #8395
        "DEVOPS_CLI_ROADMAP_INTAKE_TOTAL_TIMEOUT_S",  # #8395
        "DEVOPS_CLI_ROADMAP_ERROR_BUDGET_MODE",  # #7805
        "DEVOPS_CLI_ROADMAP_FINDING_ISSUES_ISSUE_LIMIT",  # #8890
        "DEVOPS_CLI_ROADMAP_FINDING_ISSUES_WEEKLY_ISSUE_LIMIT",  # #8890
        "DEVOPS_CLI_ROADMAP_FINDING_ISSUES_FINDINGS_LIMIT",  # #8890
        "DEVOPS_CLI_SERVICE_PREVIEW",  # #9558
        "DEVOPS_CLI_ROADMAP_ALTERNATIVES_GITHUB_TOKEN_FILE",  # #4573
        "DEVOPS_CLI_ROADMAP_PROJECT_REVIEW_TOIL_MINUTES",  # #7350
        "DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH",  # #9687
        "DEVOPS_CLI_ROADMAP_BRAIN_URL_HOSTS",  # #9687
        "DEVOPS_CLI_SERVICE_API_URL",  # #4595
        "DEVOPS_CLI_SERVICE_API_CLI_TOKEN",  # #4595
        "DEVOPS_CLI_ROADMAP_BRAIN_ENTRY_MAX_BYTES",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_VARIANT_MAX_BYTES",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_WS_PER_DAY",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_JOB_PER_DAY",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_JOB_PER_RUN",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_JOB_WRONG_PER_RUN",  # #11727
        "DEVOPS_CLI_ROADMAP_BRAIN_PENDING_WS_MAX",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_PENDING_JOB_MAX",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_PENDING_CURATOR_MAX",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_ENTRIES_OWNER_MAX",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_ENTRIES_REPO_MAX",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_ENTRIES_BYTES_MAX",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_ENTRIES_OWNER_BYTES_MAX",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_ENTRIES_REPO_BYTES_MAX",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_PENDING_WS_BYTES_MAX",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_PENDING_WS_SCOPE_BYTES_MAX",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_PENDING_JOB_BYTES_MAX",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_PENDING_JOB_SCOPE_BYTES_MAX",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_PENDING_CURATOR_BYTES_MAX",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_DENY_BYTES_MAX",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_JOBDIGEST_BYTES_MAX",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_TOKEN",  # #9693
        "DEVOPS_CLI_ROADMAP_BRAIN_URL",  # #9694
        "DEVOPS_CLI_ROADMAP_BRAIN_MEMORY_PUSH",  # #11839
        "DEVOPS_CLI_ROADMAP_BRAIN_TOTAL_BYTES_MAX",  # #9691
        "DEVOPS_CLI_ROADMAP_BRAIN_TIER_TIMEOUT_SECONDS",  # #9692
        "DEVOPS_CLI_ROADMAP_BRAIN_EMBED_TIMEOUT_SECONDS",  # #9692
        "DEVOPS_CLI_ROADMAP_BRAIN_SERVER_BUDGET_SECONDS",  # #9692
        "DEVOPS_CLI_ROADMAP_BRAIN_DENSE",  # #9692
        "DEVOPS_CLI_ROADMAP_BRAIN_COLLAPSE_DUPLICATES",  # #9692
        "DEVOPS_CLI_ROADMAP_BRAIN_GROUP_BY_FILE",  # #9692
        "DEVOPS_CLI_ROADMAP_BRAIN_SIGNALS",  # #4693
        "DEVOPS_CLI_ROADMAP_BRAIN_WEEKLY_AREA_CHECKS",  # #4693
        "DEVOPS_CLI_ROADMAP_BRAIN_WEEKLY_CAP_USD",  # #4693
        "DEVOPS_CLI_ROADMAP_BRAIN_WEEKLY_ENRICH",  # #4693
        "DEVOPS_CLI_ROADMAP_BRAIN_WEEKLY_MODE",  # #4693
        "DEVOPS_CLI_ROADMAP_BRAIN_WEEKLY_PROPOSALS",  # #4693
    }
)

_KEYRING_BEFORE = {
    "ai.api_key": "ai_api_key",
    "argocd.password": "argocd_password",
    "argocd.token": "argocd_token",
    "cloudflare.api_token": "cloudflare_api_token",
    "cloudflare.tunnel_token": "cloudflare_tunnel_token",
    "firecrawl.api_key": "firecrawl_api_key",
    "gitea.admin_password": "gitea_admin_password",
    "grafana.password": "grafana_password",
    "grafana.token": "grafana_token",
    "qdrant.api_key": "qdrant_api_key",
    "service.github_app.private_key": "service_github_app_private_key",
    "telemetry.logfire_token": "logfire_token",
    "valkey.password": "valkey_password",
}


# Credentials added after the declaration moved onto the fields.
_KEYRING_OF_LATER_CREDENTIALS = {
    "argocd.github_app_private_key": "argocd_github_app_private_key",  # #2000
    "qdrant.read_only_api_key": "qdrant_read_only_api_key",  # #3823
    "mattermost.alerts_hook": "mattermost_alerts_hook",  # #1392
    "mattermost.deploys_hook": "mattermost_deploys_hook",  # #1393
    "healthchecks.ping_url": "healthchecks_ping_url",  # #4999
    "mcp.token": "mcp_token",  # #3219
    "mcp.stage_token": "mcp_stage_token",  # #3221
    "mcp.implement_token": "mcp_implement_token",  # #3221
    "argocd.mcp_token": "argocd_mcp_token",  # #9750
    "grafana.mcp_token": "grafana_mcp_token",  # #9750
    "gemini.api_key": "gemini_api_key",  # #3113
    "anthropic.api_key": "anthropic_api_key",  # #3113
    "openrouter.api_key": "openrouter_api_key",  # #3144
    "openrouter.management_key": "openrouter_management_key",  # #8342
    "renovate.github_app_private_key": "renovate_github_app_private_key",  # #4897
    "github.release_app_private_key": "github_release_app_private_key",  # #6773
    "service.github_app.webhook_secret": "service_github_app_webhook_secret",  # #4417
    "gitea.token": "gitea_token",  # #1090
    "gitea.argocd_token": "gitea_argocd_token",  # #1082
    "gitea.gate_token": "gitea_gate_token",  # #9756
    "store.access_key_id": "store_access_key_id",  # #4761
    "store.secret_access_key": "store_secret_access_key",  # #4761
    "devcontainer.backup_password": "devcontainer_backup_password",  # #11581
    "devcontainer.backup_access_key_id": "devcontainer_backup_access_key_id",  # #11581
    "devcontainer.backup_secret_access_key": "devcontainer_backup_secret_access_key",  # #11581
    "tf.github_reader.private_key": "tf_github_reader_private_key",  # #5320
    "roadmap.brain.token": "roadmap_brain_token",  # #9693
    "roadmap.state.password": "roadmap_state_password",  # #7294
    "roadmap.state.sweep_password": "roadmap_state_sweep_password",  # #9468
    "roadmap.state.metrics_password": "roadmap_state_metrics_password",  # #9468
    "roadmap.state.brain_password": "roadmap_state_brain_password",  # #11622
    "infra.ssh_private_key": "infra_ssh_private_key",  # #7428
    "service.api.cli_token": "roadmap_api_token_cli",  # #4595
}


# Credentials removed after the declaration moved onto the fields, with their variables.
_KEYRING_OF_REMOVED_CREDENTIALS = {
    "telemetry.logfire_token": "logfire_token",  # #4515: the Logfire bridge sends to no cloud
}
_VARIABLES_OF_REMOVED_CREDENTIALS = frozenset(
    {"DEVOPS_CLI_TELEMETRY_LOGFIRE_TOKEN", "LOGFIRE_TOKEN"}  # #4515
)
# Settings that #11313 removed, with their variables.
_VARIABLES_OF_REMOVED_SETTINGS = frozenset(
    {
        "DEVOPS_CLI_DATA_LOGS_DIR",
        "DEVOPS_CLI_ROADMAP_BRAIN_DENY_BYTES_MAX",
        "DEVOPS_CLI_ROADMAP_BRAIN_JOBDIGEST_BYTES_MAX",
        "DEVOPS_CLI_SERVICE_POLL_INTERVAL_SECONDS",
        "DEVOPS_CLI_SERVICE_POLL_INTERVAL_IDLE_SECONDS",
    }
)


def _variables_read() -> set[str]:
    credential_variables = {var for ref in build_secret_registry().values() for var in ref.env_vars}
    specs = {spec.env_var for spec in env.get_all_env_var_specs()}
    return set(env.setting_variables().values()) | credential_variables | specs


def test_the_variables_are_those_before_one_for_each_read_option_that_had_none_and_later_ones() -> (
    None
):
    assert sorted(_variables_read()) == sorted(
        (_VARIABLES_BEFORE | _VARIABLES_ADDED | _VARIABLES_OF_LATER_SETTINGS)
        - _VARIABLES_OF_REMOVED_CREDENTIALS
        - _VARIABLES_OF_REMOVED_SETTINGS
    )


def test_the_keyring_entries_and_the_secret_keys_are_those_before_and_later_ones() -> None:
    keyring = {
        option: name
        for option, name in {**_KEYRING_BEFORE, **_KEYRING_OF_LATER_CREDENTIALS}.items()
        if option not in _KEYRING_OF_REMOVED_CREDENTIALS
    }
    assert (env.keyring_names(), sorted(env.secret_keys())) == (keyring, sorted(keyring))


def test_config_env_lists_every_variable_that_sets_a_setting_or_a_credential() -> None:
    """The four task reasoning efforts and the `ai.rag` variables had no spec (#2444)."""
    listed = {spec.env_var for spec in env.get_all_env_var_specs()}
    expected = set(env.setting_variables().values()) | {
        credential.env_vars[0] for credential in env.CREDENTIALS
    }
    assert (
        sorted(expected - listed),
        {
            "DEVOPS_CLI_AI_TASK_CHAT_REASONING_EFFORT",
            "DEVOPS_CLI_AI_RAG_TOP_K",
        }
        <= listed,
    ) == ([], True)


def test_every_listed_variable_has_a_description() -> None:
    assert [spec.env_var for spec in env.get_all_env_var_specs() if not spec.description] == []


def test_a_credential_that_a_file_may_hold_is_a_field_and_no_credential_has_a_variable_marker() -> (
    None
):
    settings = Settings()
    in_file = [c.key for c in env.CREDENTIALS if c.in_file]
    assert (
        [key for key in in_file if not _is_field(settings, key)],
        sorted(env.secret_keys() & env.setting_variables().keys()),
    ) == ([], [])


def _is_field(settings: Settings, key: str) -> bool:
    try:
        dotted_get(settings, key)
    except AttributeError:
        return False
    return True


def test_every_setting_variable_names_a_field() -> None:
    settings = Settings()
    assert [key for key in env.setting_variables() if not _is_field(settings, key)] == []


def test_valkey_username_is_declared_with_its_variable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Valkey client sends the ACL user that `valkey.username` names, and an empty value keeps
    the default user (#4704)."""
    from devops_cli.config.settings import load_settings

    monkeypatch.setenv("DEVOPS_CLI_VALKEY_USER", "sweep")
    assert (
        env.setting_variables().get("valkey.username"),
        load_settings().valkey.username,
        Settings().valkey.username,
    ) == ("DEVOPS_CLI_VALKEY_USER", "sweep", None)


def test_the_roadmap_state_settings_are_declared_with_their_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`roadmap.state.url` names the Valkey of the roadmap state, `roadmap.state.username` its ACL
    user and `roadmap.state.password` the credential of that user. With no value, the process
    names no instance and no user (#7294)."""
    from devops_cli.config.settings import load_settings

    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STATE_URL", "valkey://example.com:6379/0")
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STATE_USER", "brain")
    variables, loaded, default = (
        env.option_env_vars(),
        load_settings().roadmap.state,
        Settings().roadmap.state,
    )
    assert (
        [variables.get(f"roadmap.state.{name}") for name in ("url", "username", "password")],
        (loaded.url, loaded.username),
        (default.url, default.username),
    ) == (
        [
            "DEVOPS_CLI_ROADMAP_STATE_URL",
            "DEVOPS_CLI_ROADMAP_STATE_USER",
            "DEVOPS_CLI_ROADMAP_STATE_PASSWORD",
        ],
        ("valkey://example.com:6379/0", "brain"),
        (None, None),
    )


def test_the_sweep_and_metrics_passwords_of_the_check_are_declared_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`devops k8s valkey-roadmap-check` reads the passwords of the ACL users sweep and metrics
    from their own variables, and the resolvers give them (#9468)."""
    from devops_cli.config.settings import (
        get_roadmap_state_metrics_password,
        get_roadmap_state_sweep_password,
        load_settings,
    )

    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STATE_SWEEP_PASSWORD", "sweep-test-password")
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STATE_METRICS_PASSWORD", "metrics-test-password")
    settings = load_settings()
    variables = env.option_env_vars()
    assert (
        [variables.get(f"roadmap.state.{name}") for name in ("sweep_password", "metrics_password")],
        {"roadmap.state.sweep_password", "roadmap.state.metrics_password"} <= env.secret_keys(),
        get_roadmap_state_sweep_password(settings),
        get_roadmap_state_metrics_password(settings),
    ) == (
        ["DEVOPS_CLI_ROADMAP_STATE_SWEEP_PASSWORD", "DEVOPS_CLI_ROADMAP_STATE_METRICS_PASSWORD"],
        True,
        "sweep-test-password",
        "metrics-test-password",
    )


def test_config_show_prints_every_setting_and_credential_once(cli: Callable[..., Any]) -> None:
    result = cli("config", "show", "--json")
    keys = [row["key"] for row in json.loads(result.stdout)]
    assert (result.exit_code, keys) == (
        0,
        sorted(set(env.setting_variables()) | env.secret_keys()),
    )


def test_config_show_masks_a_credential_and_prints_a_setting(cli: Callable[..., Any]) -> None:
    result = cli(
        "config",
        "show",
        "--json",
        env={"DEVOPS_CLI_GRAFANA_TOKEN": "t0k3n-value", "DEVOPS_CLI_AI_MODEL": "gpt-4o"},
    )
    rows = {row["key"]: row["value"] for row in json.loads(result.stdout)}
    assert (
        result.exit_code,
        rows["grafana.token"],
        rows["ai.model"],
        "t0k3n-value" in result.stdout,
    ) == (0, "****", "gpt-4o", False)


def test_a_variable_added_for_a_read_option_sets_it(monkeypatch: pytest.MonkeyPatch) -> None:
    from devops_cli.config.settings import load_settings

    monkeypatch.setenv("DEVOPS_CLI_AI_REFERENCE_MODEL", "gpt-5")
    monkeypatch.setenv("DEVOPS_CLI_CLOUDFLARE_ACCESS_BYPASS_IPS", "192.0.2.1, 198.51.100.0/24")
    settings = load_settings()
    assert (settings.ai.reference_model, settings.cloudflare.access.bypass_ips) == (
        "gpt-5",
        ["192.0.2.1", "198.51.100.0/24"],
    )


def test_env_var_for_option_names_the_variable_of_a_setting_and_of_a_credential() -> None:
    assert (
        env.env_var_for_option("ai.tasks.chat.provider"),
        env.env_var_for_option("cloudflare.api_token"),
        env.env_var_for_option("data.dir"),
        env.env_var_for_option("ai.temperature"),
    ) == (
        "DEVOPS_CLI_AI_TASK_CHAT_PROVIDER",
        "DEVOPS_CLI_CLOUDFLARE_API_TOKEN",
        "DEVOPS_CLI_DATA_DIR",
        None,
    )


def test_the_app_private_key_constant_is_the_variable_of_its_credential() -> None:
    """Modules below the settings read the App's private key by this constant (#2444)."""
    from devops_cli.config.constants import CONST_GITHUB_APP_PRIVATE_KEY_ENV

    assert (
        env.credential("service.github_app.private_key").env_vars[0]
        == CONST_GITHUB_APP_PRIVATE_KEY_ENV
    )


def test_stage_engine_settings_and_env_vars_are_declared(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`roadmap.stage.engine` and `roadmap.stage.engine_share` declare variables (#7269)."""
    from devops_cli.config.settings import load_settings

    default = Settings().roadmap.stage
    assert (default.engine, default.engine_share) == ("coder", 0)
    variables = env.option_env_vars()
    assert (
        variables.get("roadmap.stage.engine"),
        variables.get("roadmap.stage.engine_share"),
    ) == (
        "DEVOPS_CLI_ROADMAP_STAGE_ENGINE",
        "DEVOPS_CLI_ROADMAP_STAGE_ENGINE_SHARE",
    )
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_ENGINE", "kilo")
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_ENGINE_SHARE", "25")
    loaded = load_settings().roadmap.stage
    assert (loaded.engine, loaded.engine_share) == ("kilo", 25)
