"""The alert rules of the product: promtool checks them and runs their unit tests.

The product rules, which watch the `devops_cli_` series, live in
`k8s/devops/monitoring/prometheus-rules-values.yaml`
(`serverFiles.devops_cli_alerting_rules.yml`), the second values file of the Prometheus chart
(#5292). The environment repository holds the first values file, with the rules of the
environment and the `rule_files` of the server. A rule over a series nothing in the stack serves
never fires, so an expression may name only the series in `SERVED_SERIES`, each served by a scrape,
by the OpenTelemetry collector of the environment, by a Prometheus recording rule group, or by the
Loki ruler's remote write. The k3s server runs the controller manager,
scheduler and proxy in its own process, so no scrape targets them and none of their series is
listed: a rule over them would fire on the missing target, as `KubeControllerManagerDown`,
`KubeSchedulerDown` and `KubeProxyDown` did.

The checks read files only, except the one that runs promtool: `promtool check rules` over every
product rule. It skips where promtool is not installed. It runs the promtool of the devtools
image, which the devcontainer has and which CI copies with `.github/actions/devtools-commands`
and puts on PATH. `tests/fixtures/prometheus_rules/` holds the promtool unit tests of the groups,
and a test holds each file within a budget of rule evaluations.
"""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import yaml
from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode

from devops_cli.config.constants import (
    CONST_SERVICE_METRIC_BUDGET_LIMIT,
    CONST_SERVICE_METRIC_BUDGET_SPENT,
    CONST_SERVICE_METRIC_FIX_CHECKS_JOBS,
    CONST_SERVICE_METRIC_IMPLEMENT_CONSECUTIVE_FAILURES,
    CONST_SERVICE_METRIC_IMPLEMENT_FAILURES,
    CONST_SERVICE_METRIC_IMPLEMENT_JOBS,
    CONST_SERVICE_METRIC_IMPLEMENT_REPAIR_ROUNDS,
    CONST_SERVICE_METRIC_IMPLEMENT_TOKENS,
    CONST_SERVICE_METRIC_JOB_CREATE_REFUSED,
    CONST_SERVICE_METRIC_JOB_RETRY_AFTER_SECONDS,
    CONST_SERVICE_METRIC_JOB_SUSPENDED,
    CONST_SERVICE_METRIC_JOBS,
    CONST_SERVICE_METRIC_STAGE_JOBS,
    CONST_SERVICE_METRIC_WEBHOOK_DELIVERIES,
    CONST_SERVICE_METRIC_WEBHOOK_DELIVERY_FAILURES,
)
from devops_cli.exceptions import ConfigurationError
from devops_cli.k8s.check import check_alerting_table
from devops_cli.prometheus.client import parse_duration
from devops_cli.prometheus.promql import selectors
from devops_cli.prometheus.slo_specs import SLO_RECORD_NAMES
from devops_cli.telemetry import instruments as _instruments
from devops_cli.telemetry.instruments import (
    AI_REQUESTS_TOTAL,
    AI_SPEND_USD_TOTAL,
    BRAIN_PROPOSALS_TOTAL,
    BRAIN_READS_TOTAL,
    BRAIN_SYNC_LAG,
    BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS,
    BRAIN_TASK_RUNS_TOTAL,
    COMMAND_TOTAL,
    DECISION_POINT_TOTAL,
    GITHUB_RATE_LIMIT_LIMIT,
    GITHUB_RATE_LIMIT_REMAINING,
    GITHUB_REQUESTS_TOTAL,
    GITHUB_THROTTLE_WAIT,
    PAGE_TEXT_FETCHES_TOTAL,
    RAG_INGEST_LAST_SUCCESS_TIMESTAMP,
    RESEARCH_OPEN_FINDINGS,
    ROADMAP_ALTERNATIVES_UNCHECKED_ITEMS,
    ROADMAP_ISSUE_BRANCHES,
    ROADMAP_ITEM_AGE,
    ROADMAP_OLDEST_ITEM,
    ROADMAP_ROW_USEFUL_TOTAL,
    ROADMAP_TOOL_CALLS_PER_RUN,
    ROADMAP_TOOL_CALLS_TOTAL,
    VALKEY_CACHE_ERRORS_TOTAL,
    WEB_SEARCHES_TOTAL,
)
from tests.support.paths import FIXTURES, REPO_ROOT
from tests.support.promtool import promtool

if TYPE_CHECKING:
    from devops_cli.prometheus.slo_specs import SloSpec

K8S = REPO_ROOT / "k8s"
K8S_README = K8S / "README.md"
CLUSTER_DOC = REPO_ROOT / "docs" / "CLUSTER.md"
PRODUCT_RULES_VALUES = K8S / "devops" / "monitoring" / "prometheus-rules-values.yaml"
ROADMAP_SERVICE_RULE_TESTS = FIXTURES / "prometheus_rules" / "roadmap_service_tests.yaml"
DEVOPS_CLI_METRIC_SERIES_RULE_TESTS = (
    FIXTURES / "prometheus_rules" / "devops_cli_metric_series_over_budget.yaml"
)
ROADMAP_START_GATE_RULE_TESTS = FIXTURES / "prometheus_rules" / "roadmap_start_gate_tests.yaml"
ROADMAP_SWEEP_STALLED_RULE_TESTS = (
    FIXTURES / "prometheus_rules" / "roadmap_sweep_stalled_tests.yaml"
)
ROADMAP_SERVICE_MODEL_REQUESTS_RULE_TESTS = (
    FIXTURES / "prometheus_rules" / "roadmap_service_model_requests_tests.yaml"
)
ROADMAP_SERVICE_RECORDING_RULE_TESTS = (
    FIXTURES / "prometheus_rules" / "roadmap_service_recording_tests.yaml"
)
ROADMAP_ROW_PODS_RULE_TESTS = FIXTURES / "prometheus_rules" / "roadmap_row_pods_tests.yaml"
ROADMAP_SERVICE_WEBHOOKS_RULE_TESTS = (
    FIXTURES / "prometheus_rules" / "roadmap_service_webhooks_tests.yaml"
)
ROADMAP_SERVICE_ACTIVITY_RULE_TESTS = (
    FIXTURES / "prometheus_rules" / "roadmap_service_activity_tests.yaml"
)
ROADMAP_SERVICE_ACTIVITY_HOURLY_RULE_TESTS = (
    FIXTURES / "prometheus_rules" / "roadmap_service_activity_hourly_tests.yaml"
)
ROADMAP_SERVICE_ITEMS_RULE_TESTS = (
    FIXTURES / "prometheus_rules" / "roadmap_service_items_tests.yaml"
)
ROADMAP_SERVICE_TOOLS_RULE_TESTS = (
    FIXTURES / "prometheus_rules" / "roadmap_service_tools_tests.yaml"
)
ROADMAP_SERVICE_OUTCOMES_RULE_TESTS = (
    FIXTURES / "prometheus_rules" / "roadmap_service_outcomes_tests.yaml"
)
ROADMAP_STEWARDS_RULE_TESTS = FIXTURES / "prometheus_rules" / "roadmap_stewards_tests.yaml"
ROADMAP_JOB_GRADES_RULE_TESTS = FIXTURES / "prometheus_rules" / "roadmap_job_grades_tests.yaml"
BROWSER_RULE_TESTS = FIXTURES / "prometheus_rules" / "browser_tests.yaml"
MCP_SERVER_RULE_TESTS = FIXTURES / "prometheus_rules" / "mcp_server_tests.yaml"
RESEARCH_RULE_TESTS = FIXTURES / "prometheus_rules" / "research_tests.yaml"
REPOS_DRIFT_RULE_TESTS = FIXTURES / "prometheus_rules" / "repos_drift_tests.yaml"
AI_SPEND_RULE_TESTS = FIXTURES / "prometheus_rules" / "ai_spend_tests.yaml"
OPENROUTER_RECONCILE_RULE_TESTS = FIXTURES / "prometheus_rules" / "openrouter_reconcile_tests.yaml"
LLM_GATEWAY_RULE_TESTS = FIXTURES / "prometheus_rules" / "llm_gateway_tests.yaml"
RAG_INGEST_RULE_TESTS = FIXTURES / "prometheus_rules" / "rag_ingest_tests.yaml"
ROADMAP_PERSON_CAUSE_RULE_TESTS = FIXTURES / "prometheus_rules" / "roadmap_person_cause_tests.yaml"
ARGO_WORKFLOWS_RULE_TESTS = FIXTURES / "prometheus_rules" / "argo_workflows_tests.yaml"
DEVOPS_CLI_COMMANDS_RULE_TESTS = FIXTURES / "prometheus_rules" / "devops_cli_commands_tests.yaml"
PROJECT_BRAIN_RULE_TESTS = FIXTURES / "prometheus_rules" / "project_brain_tests.yaml"
PROJECT_BRAIN_CONFLICT_TESTS = FIXTURES / "prometheus_rules" / "project_brain_endpoint_tests.yaml"
VALKEY_ROADMAP_RULE_TESTS = FIXTURES / "prometheus_rules" / "valkey_roadmap_tests.yaml"
VALKEY_CACHE_RULE_TESTS = FIXTURES / "prometheus_rules" / "valkey_cache_tests.yaml"
# The SLO groups of #4709: the render of the Sloth specs of k8s/devops/monitoring/slos/, one case
# file for each.
SLO_ROADMAP_SERVICE_ROUNDS_RULE_TESTS = (
    FIXTURES / "prometheus_rules" / "slo_roadmap_service_rounds_tests.yaml"
)
SLO_RUNNER_JOBS_DURATION_RULE_TESTS = (
    FIXTURES / "prometheus_rules" / "slo_runner_jobs_duration_tests.yaml"
)
SLO_LLM_GATEWAY_REQUESTS_RULE_TESTS = (
    FIXTURES / "prometheus_rules" / "slo_llm_gateway_requests_tests.yaml"
)
SLO_LLM_GATEWAY_LATENCY_RULE_TESTS = (
    FIXTURES / "prometheus_rules" / "slo_llm_gateway_latency_tests.yaml"
)
SLO_BRAIN_MCP_AVAILABILITY_RULE_TESTS = (
    FIXTURES / "prometheus_rules" / "slo_brain_mcp_availability_tests.yaml"
)
SLO_BRAIN_MCP_LATENCY_RULE_TESTS = (
    FIXTURES / "prometheus_rules" / "slo_brain_mcp_latency_tests.yaml"
)
# The Sloth spec of the runner Jobs SLO, whose two event queries #10339 changed.
SLO_SPECS = K8S / "devops" / "monitoring" / "slos"
SLO_RUNNER_JOBS_DURATION_SPEC = SLO_SPECS / "runner-jobs-duration.yaml"

ROADMAP_SERVICE_GROUP = "roadmap-service"
# The row work series that the group records for its alerts, the dashboards and the start page
# (#4562).
ROADMAP_SERVICE_RECORDING_GROUP = "roadmap-service-recording"
# The group of the Service's webhook route, apart from the Service's group (#2476).
ROADMAP_SERVICE_WEBHOOKS_GROUP = "roadmap-service-webhooks"
# The Service's writes, the deliveries of its own writes and its web search (#2475).
ROADMAP_SERVICE_ACTIVITY_GROUP = "roadmap-service-activity"
# The age of the oldest roadmap item in each state, and its alert (#2919).
ROADMAP_SERVICE_ITEMS_GROUP = "roadmap-service-items"
# The tools of the stage planner that no run called (#3240).
ROADMAP_SERVICE_TOOLS_GROUP = "roadmap-service-tools"
# Outcome and decision-point fallback rules (#4868).
ROADMAP_SERVICE_OUTCOMES_GROUP = "roadmap-service-outcomes"
# Daily spend and resolve no-success alerts for the steward rows (#4822).
ROADMAP_STEWARDS_GROUP = "roadmap-stewards"
# Job grades, Wilson bounds, and per-success resource recording rules (#5172).
ROADMAP_JOB_GRADES_GROUP = "roadmap-job-grades"
# Each group of the roadmap Service, with a file of promtool unit tests of its rules. A group
# whose cases need two evaluation intervals has one file for each interval.
ROADMAP_SERVICE_GROUP_TESTS = (
    (ROADMAP_SERVICE_GROUP, ROADMAP_SERVICE_RULE_TESTS),
    (ROADMAP_SERVICE_GROUP, DEVOPS_CLI_METRIC_SERIES_RULE_TESTS),
    (ROADMAP_SERVICE_GROUP, ROADMAP_START_GATE_RULE_TESTS),
    (ROADMAP_SERVICE_GROUP, ROADMAP_SERVICE_MODEL_REQUESTS_RULE_TESTS),
    (ROADMAP_SERVICE_GROUP, ROADMAP_SWEEP_STALLED_RULE_TESTS),
    (ROADMAP_SERVICE_RECORDING_GROUP, ROADMAP_SERVICE_RECORDING_RULE_TESTS),
    (
        (ROADMAP_SERVICE_RECORDING_GROUP, ROADMAP_SERVICE_GROUP),
        ROADMAP_ROW_PODS_RULE_TESTS,
    ),
    (ROADMAP_SERVICE_WEBHOOKS_GROUP, ROADMAP_SERVICE_WEBHOOKS_RULE_TESTS),
    (ROADMAP_SERVICE_ACTIVITY_GROUP, ROADMAP_SERVICE_ACTIVITY_RULE_TESTS),
    (ROADMAP_SERVICE_ACTIVITY_GROUP, ROADMAP_SERVICE_ACTIVITY_HOURLY_RULE_TESTS),
    (ROADMAP_SERVICE_ITEMS_GROUP, ROADMAP_SERVICE_ITEMS_RULE_TESTS),
    (ROADMAP_SERVICE_TOOLS_GROUP, ROADMAP_SERVICE_TOOLS_RULE_TESTS),
    (ROADMAP_SERVICE_OUTCOMES_GROUP, ROADMAP_SERVICE_OUTCOMES_RULE_TESTS),
    (ROADMAP_JOB_GRADES_GROUP, ROADMAP_JOB_GRADES_RULE_TESTS),
    (ROADMAP_STEWARDS_GROUP, ROADMAP_STEWARDS_RULE_TESTS),
)
# The page fetches of the browser server and its Deployment (#8050).
BROWSER_GROUP = "browser"
# The alert over the replicas of Deployment devops/mcp-server (#3600).
MCP_SERVER_GROUP = "mcp-server"
# The rule over the open findings of `devops research sweep` (#3899).
RESEARCH_GROUP = "research"
# The rules over the nightly drift check of the repository settings (#6783).
REPOS_DRIFT_GROUP = "repos-drift"
# The rules over the daily USD spend of the hosted models (#4222).
AI_SPEND_GROUP = "ai-spend"
# The rule over failed daily OpenRouter spend reconciliation Jobs (#6165).
OPENROUTER_RECONCILE_GROUP = "openrouter-reconcile"
# The rules over gateway calls missing or delaying their first token (#5999).
LLM_GATEWAY_GROUP = "llm-gateway"
# The rule over the freshness of the RAG index, which fires on a missing series too (#4566).
RAG_INGEST_GROUP = "rag-ingest"
# The alert on the inflow of the person causes of the roadmap (#2968, #8970).
ROADMAP_PERSON_CAUSE_GROUP = "roadmap-person-cause"
# The rules over the failed and the Pending Workflows of the Argo Workflows controller (#6595).
ARGO_WORKFLOWS_GROUP = "argo-workflows"
# The rule over the commands that fail in a loop, of each command group and job (#8408).
DEVOPS_CLI_COMMANDS_GROUP = "devops-cli-commands"
# The rules over project brain upkeep, reads, sync lag, and durable storage (#4699).
PROJECT_BRAIN_GROUP = "project-brain"
# The rules over valkey-roadmap availability and sentinel presence (#4563).
VALKEY_ROADMAP_GROUP = "valkey-roadmap"
# The rule over the commands that the Valkey cache tier refused (#9201).
VALKEY_CACHE_GROUP = "valkey-cache"


# The four SLO groups of #4709, one for each Sloth spec of k8s/devops/monitoring/slos/: the row
# runs of the roadmap Service, the duration of its runner Jobs and the requests and the latency of
# the LLM gateway.
def _sloth_groups(slug: str) -> tuple[str, ...]:
    """The three Sloth v0.16.0 rule group names generated for one SLO spec."""
    return (
        f"sloth-slo-sli-recordings-{slug}",
        f"sloth-slo-meta-recordings-{slug}",
        f"sloth-slo-alerts-{slug}",
    )


SLO_ROADMAP_SERVICE_ROUNDS_GROUP = _sloth_groups("roadmap-service-rounds")
SLO_RUNNER_JOBS_DURATION_GROUP = _sloth_groups("runner-jobs-duration")
SLO_LLM_GATEWAY_REQUESTS_GROUP = _sloth_groups("llm-gateway-requests")
SLO_LLM_GATEWAY_LATENCY_GROUP = _sloth_groups("llm-gateway-latency")
SLO_BRAIN_MCP_AVAILABILITY_GROUP = _sloth_groups("brain-mcp-availability")
SLO_BRAIN_MCP_LATENCY_GROUP = _sloth_groups("brain-mcp-latency")
# Each group whose rules have promtool unit tests, with a file of its tests.
RULE_GROUP_TESTS = (
    *ROADMAP_SERVICE_GROUP_TESTS,
    (BROWSER_GROUP, BROWSER_RULE_TESTS),
    (MCP_SERVER_GROUP, MCP_SERVER_RULE_TESTS),
    (RESEARCH_GROUP, RESEARCH_RULE_TESTS),
    (REPOS_DRIFT_GROUP, REPOS_DRIFT_RULE_TESTS),
    (AI_SPEND_GROUP, AI_SPEND_RULE_TESTS),
    (OPENROUTER_RECONCILE_GROUP, OPENROUTER_RECONCILE_RULE_TESTS),
    (LLM_GATEWAY_GROUP, LLM_GATEWAY_RULE_TESTS),
    (RAG_INGEST_GROUP, RAG_INGEST_RULE_TESTS),
    (ROADMAP_PERSON_CAUSE_GROUP, ROADMAP_PERSON_CAUSE_RULE_TESTS),
    (ARGO_WORKFLOWS_GROUP, ARGO_WORKFLOWS_RULE_TESTS),
    (DEVOPS_CLI_COMMANDS_GROUP, DEVOPS_CLI_COMMANDS_RULE_TESTS),
    (PROJECT_BRAIN_GROUP, PROJECT_BRAIN_RULE_TESTS),
    (PROJECT_BRAIN_GROUP, PROJECT_BRAIN_CONFLICT_TESTS),
    (VALKEY_ROADMAP_GROUP, VALKEY_ROADMAP_RULE_TESTS),
    (VALKEY_CACHE_GROUP, VALKEY_CACHE_RULE_TESTS),
    (SLO_ROADMAP_SERVICE_ROUNDS_GROUP, SLO_ROADMAP_SERVICE_ROUNDS_RULE_TESTS),
    (SLO_RUNNER_JOBS_DURATION_GROUP, SLO_RUNNER_JOBS_DURATION_RULE_TESTS),
    (SLO_LLM_GATEWAY_REQUESTS_GROUP, SLO_LLM_GATEWAY_REQUESTS_RULE_TESTS),
    (SLO_LLM_GATEWAY_LATENCY_GROUP, SLO_LLM_GATEWAY_LATENCY_RULE_TESTS),
    (SLO_BRAIN_MCP_AVAILABILITY_GROUP, SLO_BRAIN_MCP_AVAILABILITY_RULE_TESTS),
    (SLO_BRAIN_MCP_LATENCY_GROUP, SLO_BRAIN_MCP_LATENCY_RULE_TESTS),
)
RULE_TEST_IDS = [rule_tests.stem for _, rule_tests in RULE_GROUP_TESTS]
PROMTOOL_UNIT_TESTS = RULE_GROUP_TESTS
# promtool evaluates the rules of a group once each `evaluation_interval` of a file, from 0 to
# the last `eval_time` of a case. A case of 150 hours at 1 minute made 9,000 rounds of a group
# of 4 rules and took 64 s on a CI runner (#4456). The longest case of the other files makes 390.
MAX_PROMTOOL_ROUNDS = 1_000

# The row work selectors that the recording group shares (#4562): the metrics that each selector
# reads, and the record name of its rule. A single-metric selector's record name holds its metric;
# the budget ratio's holds `_per_` and `ratio`.
COVERED_ROW_WORK_SELECTORS = (
    ((CONST_SERVICE_METRIC_JOBS,), "repo_lane_row:devops_cli_service_jobs_total:increase1h"),
    (
        (CONST_SERVICE_METRIC_BUDGET_SPENT, CONST_SERVICE_METRIC_BUDGET_LIMIT),
        "service:devops_cli_service_budget_requests_per_limit:ratio",
    ),
    (
        (CONST_SERVICE_METRIC_JOB_SUSPENDED,),
        "repo_row_class:devops_cli_service_job_suspended:max",
    ),
)
# The record names of the row work series: each is a series that the server serves, because the
# group records it.
RECORDED_ROW_WORK_SERIES = tuple(record for _, record in COVERED_ROW_WORK_SELECTORS)

# The gauge, the run counter and the lock-take counter of the Argo Workflows controller, scraped
# through the ServiceMonitor `argo-workflows-workflow-controller`, and the series that records the
# Pending sum of the gauge (#4606, #6595, #10732).
ARGO_WORKFLOWS_GAUGE = "argo_workflows_gauge"
ARGO_WORKFLOWS_TEMPLATE_RUNS = "argo_workflows_workflowtemplate_triggered_total"
ARGO_WORKFLOWS_LOCKS_TAKEN = "argo_workflows_locks_taken_total"
ROADMAP_PENDING_WORK_RECORD = "devops_cli:roadmap_pending_work:sum"

# Every series an alert rule may select, by what serves it.
SERVED_SERIES = frozenset(
    {
        # Recorded by Prometheus for every scrape.
        "up",
        "scrape_samples_scraped",
        # kube-state-metrics, deployed and scraped by k8s-monitoring.
        "kube_daemonset_annotations",
        "kube_node_status_condition",
        "kube_persistentvolumeclaim_info",
        "kube_persistentvolumeclaim_resource_requests_storage_bytes",
        "kube_pod_info",
        "kube_pod_spec_volumes_persistentvolumeclaims_info",
        "kube_secret_info",
        # The roadmap Service's restarts and replicas (#2472).
        "kube_deployment_spec_replicas",
        # The Gateways of agentgateway, scraped for the gateway failures of the brain-mcp SLO 6
        # (#9693, #10735).
        "agentgateway_requests_total",
        # The brain-mcp Deployment (#9693).
        "devops_cli_brain_hash_total_bytes",
        # Reconcile sweep dead-man gauge (#4574), the time that the maintenance pause last stopped a
        # scheduled run, and the trigger counter that names each configured repository (#11120).
        "devops_cli_roadmap_sweep_last_success_timestamp_seconds",
        "devops_cli_roadmap_run_last_paused_timestamp_seconds",
        "devops_cli_service_triggers_total",
        "devops_cli_brain_proposal_oldest_age_seconds",
        "devops_cli_brain_task_mode",
        "devops_cli_brain_conflicts_open",
        "devops_cli_brain_mcp_requests_total",
        "devops_cli_brain_mcp_request_duration_seconds_bucket",
        "kube_deployment_status_replicas_available",
        "kube_deployment_status_replicas_unavailable",
        "kube_pod_container_status_restarts_total",
        # The last termination reason of the restarted roadmap Service container (#10481).
        "kube_pod_container_status_last_terminated_reason",
        "kube_pod_status_ready",
        # The memory limit and the working set of the roadmap Service's container (#4116).
        "kube_pod_container_resource_limits",
        "container_memory_working_set_bytes",
        # The tasks and the task limit of each pod of namespace devops (#8405): cAdvisor of the
        # kubelet, kept by k8s-monitoring (#6342).
        "container_threads",
        "container_threads_max",
        # Not in the chart's default allow list: `metricsTuning.includeMetrics` keeps it (#1817).
        "kube_ingress_path",
        # The kubelet, scraped by k8s-monitoring (its default allow list), reports these only for
        # volumes whose plugin measures them. No claim on this cluster does (local-path volumes
        # are host directories), so the rule over them stays silent until one does.
        "kubelet_volume_stats_available_bytes",
        "kubelet_volume_stats_capacity_bytes",
        # node-exporter, scraped by k8s-monitoring's host metrics with no allow list (#1129);
        # systemd unit state comes from the collector #1080 turned on.
        "node_boot_time_seconds",
        "node_filesystem_avail_bytes",
        "node_filesystem_size_bytes",
        "node_systemd_unit_state",
        "node_time_seconds",
        # The DCGM exporter on every GPU node, through k8s-monitoring's dcgm-exporter integration.
        "DCGM_FI_DEV_GPU_TEMP",
        "DCGM_FI_DEV_POWER_USAGE",
        # The Prometheus server's self-scrape (`scrapeConfigs.prometheus`).
        "prometheus_config_last_reload_successful",
        "prometheus_notifications_alertmanagers_discovered",
        "prometheus_notifications_dropped_total",
        "prometheus_rule_evaluation_failures_total",
        "prometheus_tsdb_compactions_failed_total",
        "prometheus_tsdb_head_chunks_storage_size_bytes",
        "prometheus_tsdb_retention_limit_bytes",
        "prometheus_tsdb_size_retentions_total",
        "prometheus_tsdb_storage_blocks_bytes",
        "prometheus_tsdb_wal_storage_size_bytes",
        # Alloy collectors, scraped by k8s-monitoring's Alloy integration within its default allow
        # list (#1131).
        "loki_write_dropped_entries_total",
        "loki_write_sent_entries_total",
        "prometheus_remote_storage_samples_failed_total",
        # Loki, scraped by k8s-monitoring's Loki integration within its default allow list, which
        # finds Loki's pods only where the logging stack runs.
        "loki_compactor_apply_retention_last_successful_run_timestamp_seconds",
        "loki_request_duration_seconds_count",
        # The OpenTelemetry collector's own telemetry, scraped by the server's kubernetes-pods
        # job (#1642). Each send_failed counter starts at the first send that fails.
        "otelcol_exporter_queue_capacity",
        "otelcol_exporter_queue_size",
        "otelcol_exporter_send_failed_log_records",
        "otelcol_exporter_send_failed_metric_points",
        "otelcol_exporter_send_failed_spans",
        # Pyroscope, scraped through its ServiceMonitor (#1131, #1134).
        "pyroscope_request_duration_seconds_count",
        # Alertmanager, found through its pod annotations by k8s-monitoring's annotation
        # autodiscovery.
        "alertmanager_config_last_reload_successful",
        "alertmanager_notifications_failed_total",
        # The CloudNativePG metrics exporter of each instance, through the PodMonitors
        # `mattermost-db` (#1391) and `llm-gateway-db` (#4994).
        "cnpg_backends_total",
        "cnpg_collector_pg_wal",
        "cnpg_collector_up",
        "cnpg_pg_database_size_bytes",
        "cnpg_pg_settings_setting",
        # SeaweedFS, through the ServiceMonitors that its operator makes from the Seaweed CR of
        # namespace object-store (#4750).
        "SeaweedFS_master_is_leader",
        "SeaweedFS_master_under_replicated_volumes",
        "SeaweedFS_volumeServer_read_only_volumes",
        "SeaweedFS_volumeServer_resource",
        # Argo CD, cloudflared, CoreDNS (#822), and Valkey redis_exporter (#551, #2094).
        "argocd_app_info",
        "cloudflared_tunnel_ha_connections",
        "coredns_dns_responses_total",
        "redis_instance_info",
        "redis_memory_max_bytes",
        "redis_memory_used_bytes",
        "redis_rejected_connections_total",
        "redis_up",
        # The roadmap Service (#2472): the series of its /metrics, which k8s-monitoring's
        # annotation autodiscovery scrapes, and the instruments it sends over OTLP. A histogram
        # is a native histogram under the instrument's own name.
        CONST_SERVICE_METRIC_BUDGET_LIMIT,
        CONST_SERVICE_METRIC_BUDGET_SPENT,
        CONST_SERVICE_METRIC_JOBS,
        # The fix-checks Jobs that the watch row starts and reports (#5027).
        CONST_SERVICE_METRIC_FIX_CHECKS_JOBS,
        # The stage Jobs that the stage row reports and the implement failures by class (#6821).
        CONST_SERVICE_METRIC_STAGE_JOBS,
        CONST_SERVICE_METRIC_IMPLEMENT_FAILURES,
        CONST_SERVICE_METRIC_IMPLEMENT_JOBS,
        CONST_SERVICE_METRIC_IMPLEMENT_REPAIR_ROUNDS,
        CONST_SERVICE_METRIC_IMPLEMENT_TOKENS,
        # The stops of one failure class in a row, by repository and class (#6039).
        CONST_SERVICE_METRIC_IMPLEMENT_CONSECUTIVE_FAILURES,
        # The suspended rows and the seconds before each runs again (#4065).
        CONST_SERVICE_METRIC_JOB_SUSPENDED,
        CONST_SERVICE_METRIC_JOB_RETRY_AFTER_SECONDS,
        "devops_cli_service_state_unkept",
        # The Job creates that the API refused, which the gauge of the job launcher sets, and the
        # rounds that failed before any row ran, which the Service increments (#9201).
        CONST_SERVICE_METRIC_JOB_CREATE_REFUSED,
        CONST_SERVICE_METRIC_WEBHOOK_DELIVERIES,
        # GitHub's record of the failed deliveries of the hooks, set by the metrics row (#5017).
        CONST_SERVICE_METRIC_WEBHOOK_DELIVERY_FAILURES,
        AI_REQUESTS_TOTAL.name,
        # The commands of each devops process, by command group and status (#8408).
        COMMAND_TOTAL.name,
        # The USD spend of the model calls, priced by the model that the client asked for (#4222),
        # and the gateway counter that holds the same spend with the `end_user` of each caller
        # (#9201).
        AI_SPEND_USD_TOTAL.name,
        "litellm_spend_metric_total",
        # The gateway calls that another model answered after the requested one failed (#11176).
        "litellm_deployment_successful_fallbacks_total",
        # The commands of the Valkey cache tier that it refused or that failed, by op and error
        # (#9201).
        VALKEY_CACHE_ERRORS_TOTAL.name,
        # The page fetches of the Service through the browser server (#8050).
        PAGE_TEXT_FETCHES_TOTAL.name,
        WEB_SEARCHES_TOTAL.name,
        GITHUB_REQUESTS_TOTAL.name,
        GITHUB_THROTTLE_WAIT.name,
        # The budget that remains of the GitHub rate limit and its limit, which the Service sends
        # (#9201).
        GITHUB_RATE_LIMIT_REMAINING.name,
        GITHUB_RATE_LIMIT_LIMIT.name,
        # The age of each roadmap phase and its number, and counts (#2919, #5495).
        ROADMAP_ITEM_AGE.name,
        *(
            [getattr(_instruments, "ROADMAP_ITEMS").name]
            if hasattr(_instruments, "ROADMAP_ITEMS")
            else []
        ),
        ROADMAP_OLDEST_ITEM.name,
        *(
            [getattr(_instruments, "ROADMAP_STALLED_ITEMS").name]
            if hasattr(_instruments, "ROADMAP_STALLED_ITEMS")
            else []
        ),
        # The open findings of the research sweep, by severity (#3899).
        RESEARCH_OPEN_FINDINGS.name,
        # The rows of the nightly drift check of each repository, by state (#6783).
        *(
            [getattr(_instruments, "REPOS_DRIFT_ROWS").name]
            if hasattr(_instruments, "REPOS_DRIFT_ROWS")
            else []
        ),
        # The items that the alternatives check has not checked, sent by its row (#2950).
        ROADMAP_ALTERNATIVES_UNCHECKED_ITEMS.name,
        # The calls of the stage planner's tools, and its plan runs (#3240).
        ROADMAP_TOOL_CALLS_PER_RUN.name,
        ROADMAP_TOOL_CALLS_TOTAL.name,
        DECISION_POINT_TOTAL.name,
        # Freshness of the in-cluster RAG ingest runs (#1653).
        RAG_INGEST_LAST_SUCCESS_TIMESTAMP.name,
        # The recorded row work series of the roadmap Service (#4562): the failed jobs of the
        # last hour, the budget used ratio and the suspended rows.
        *RECORDED_ROW_WORK_SERIES,
        # The Workflows that wait, from the Argo Workflows controller, and the series that records
        # their sum (#4606).
        ARGO_WORKFLOWS_GAUGE,
        # The items that a typed person cause adds to the roadmap (#8970).
        "devops_cli_roadmap_person_cause_inflow_total",
        ARGO_WORKFLOWS_TEMPLATE_RUNS,
        ARGO_WORKFLOWS_LOCKS_TAKEN,
        ROADMAP_PENDING_WORK_RECORD,
        # The five series of the four SLO groups of #4709: the start and the end of each runner Job
        # of the runner image, and the requests and the latency of the LLM gateway.
        "kube_job_status_start_time",
        "kube_job_status_completion_time",
        "kube_job_status_failed",
        "litellm_proxy_total_requests_metric_total",
        "litellm_proxy_failed_requests_metric_total",
        "litellm_request_total_latency_metric_bucket",
        "litellm_llm_api_time_to_first_token_metric_count",
        "litellm_llm_api_time_to_first_token_metric_bucket",
        # The series that the four SLO groups record, one group for each Sloth spec (#4709).
        *SLO_RECORD_NAMES,
        # The resource attributes of each stream that the OTLP receiver of Prometheus writes, one
        # series for each stream of a job and instance (#4697).
        "target_info",
        # Project brain metrics sent through the OpenTelemetry collector (#9612).
        BRAIN_READS_TOTAL.name,
        BRAIN_SYNC_LAG.name,
        BRAIN_PROPOSALS_TOTAL.name,
        BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS.name,
        BRAIN_TASK_RUNS_TOTAL.name,
        # Open roadmap issue branch gauge sent through the OpenTelemetry collector (#9612).
        ROADMAP_ISSUE_BRANCHES.name,
        # Useful-share counter for the resolve and split steward rows, sent through OTel (#8886).
        ROADMAP_ROW_USEFUL_TOTAL.name,
        # Per-minute job result metrics recorded by the Loki ruler and remote-written to Prometheus
        # (`k8s/devops/monitoring/loki-rules-values.yaml`, #9612).
        "devops_cli:job_attempts:count1m",
        "devops_cli:job_cost_usd_micros:sum1m",
        "devops_cli:job_gh_requests:sum1m",
        "devops_cli:job_model_calls:sum1m",
        "devops_cli:job_seconds:sum1m",
        "devops_cli:job_tokens:sum1m",
        # Job grade and efficiency series recorded by Prometheus rule group `roadmap-job-grades`
        # (`k8s/devops/monitoring/prometheus-rules-values.yaml`, #9612).
        "devops_cli:job_all_attempts:sum6h",
        "devops_cli:job_all_attempts:sum24h",
        "devops_cli:job_all_attempts:sum7d",
        "devops_cli:job_attempts:sum6h",
        "devops_cli:job_attempts:sum24h",
        "devops_cli:job_attempts:sum7d",
        "devops_cli:job_attempts:sum28d",
        "devops_cli:job_baseline_ready:bool",
        "devops_cli:job_cost_usd_micros_efficiency_signal:bool7d",
        "devops_cli:job_cost_usd_micros_per_success:median7d",
        "devops_cli:job_cost_usd_micros_per_success:median28d",
        "devops_cli:job_cost_usd_micros_per_success:p90_28d",
        "devops_cli:job_cost_usd_micros_per_success:ratio1m",
        "devops_cli:job_cost_usd_micros_per_success:ratio6h",
        "devops_cli:job_cost_usd_micros_per_success:ratio24h",
        "devops_cli:job_cost_usd_micros_per_success:ratio7d",
        "devops_cli:job_first_pass_attempts:sum6h",
        "devops_cli:job_first_pass_attempts:sum24h",
        "devops_cli:job_first_pass_attempts:sum7d",
        "devops_cli:job_first_pass_ratio:ratio6h",
        "devops_cli:job_first_pass_ratio:ratio24h",
        "devops_cli:job_first_pass_ratio:ratio7d",
        "devops_cli:job_gh_requests_per_success:ratio6h",
        "devops_cli:job_gh_requests_per_success:ratio24h",
        "devops_cli:job_gh_requests_per_success:ratio7d",
        "devops_cli:job_grade:grade6h",
        "devops_cli:job_grade:grade24h",
        "devops_cli:job_grade:grade7d",
        "devops_cli:job_infra_share:ratio6h",
        "devops_cli:job_infra_share:ratio24h",
        "devops_cli:job_infra_share:ratio7d",
        "devops_cli:job_model_calls_per_success:ratio6h",
        "devops_cli:job_model_calls_per_success:ratio24h",
        "devops_cli:job_model_calls_per_success:ratio7d",
        "devops_cli:job_point_grade:grade6h",
        "devops_cli:job_point_grade:grade24h",
        "devops_cli:job_point_grade:grade7d",
        "devops_cli:job_seconds_efficiency_signal:bool7d",
        "devops_cli:job_seconds_per_success:median7d",
        "devops_cli:job_seconds_per_success:median28d",
        "devops_cli:job_seconds_per_success:p90_28d",
        "devops_cli:job_seconds_per_success:ratio1m",
        "devops_cli:job_seconds_per_success:ratio6h",
        "devops_cli:job_seconds_per_success:ratio24h",
        "devops_cli:job_seconds_per_success:ratio7d",
        "devops_cli:job_success_pchart_lower:ratio7d",
        "devops_cli:job_success_ratio:ratio6h",
        "devops_cli:job_success_ratio:ratio24h",
        "devops_cli:job_success_ratio:ratio7d",
        "devops_cli:job_success_ratio:ratio28d",
        "devops_cli:job_success_wilson_lower:ratio6h",
        "devops_cli:job_success_wilson_lower:ratio24h",
        "devops_cli:job_success_wilson_lower:ratio7d",
        "devops_cli:job_success_wilson_upper:ratio6h",
        "devops_cli:job_success_wilson_upper:ratio24h",
        "devops_cli:job_success_wilson_upper:ratio7d",
        "devops_cli:job_successes:sum6h",
        "devops_cli:job_successes:sum24h",
        "devops_cli:job_successes:sum7d",
        "devops_cli:job_successes:sum28d",
        "devops_cli:job_tokens_efficiency_signal:bool7d",
        "devops_cli:job_tokens_per_success:median7d",
        "devops_cli:job_tokens_per_success:median28d",
        "devops_cli:job_tokens_per_success:p90_28d",
        "devops_cli:job_tokens_per_success:ratio1m",
        "devops_cli:job_tokens_per_success:ratio6h",
        "devops_cli:job_tokens_per_success:ratio24h",
        "devops_cli:job_tokens_per_success:ratio7d",
        "devops_cli:job_under_normal:bool7d",
    }
)


@cache
def _yaml(path: Path) -> dict[str, Any]:
    """A values file, read once; the tests only read it."""
    loaded: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return loaded


def _rule_files() -> dict[str, dict[str, Any]]:
    """Each rule file of the product values that holds groups, by its key of `serverFiles`."""
    server_files = _yaml(PRODUCT_RULES_VALUES)["serverFiles"]
    return {key: rules for key, rules in server_files.items() if (rules or {}).get("groups")}


def _unserved(expression: str) -> list[str]:
    """Each selector in an expression that names no metric or one nothing serves."""
    return [
        f"{expression}: {selector.metric}"
        for selector in selectors(expression)
        if selector.metric not in SERVED_SERIES
    ]


def _unserved_in_rules(groups: list[dict[str, Any]]) -> list[str]:
    """Each unserved selector across every alerting and recording rule expression of `groups`."""
    return [
        finding
        for group in groups
        for rule in group.get("rules", [])
        for finding in _unserved(str(rule.get("expr", "")))
    ]


def test_each_product_rule_expression_names_only_served_series() -> None:
    """Every alerting and recording rule expression in the product rules selects only SERVED_SERIES (#9612)."""
    findings = [
        f"{file_key}: {finding}"
        for file_key, rules in _rule_files().items()
        for finding in _unserved_in_rules(rules.get("groups", []))
    ]
    assert findings == []


def test_the_rule_check_reports_an_unlisted_series() -> None:
    """`_unserved_in_rules` flags an expression that selects a series absent from SERVED_SERIES (#9612)."""
    expr = 'absent(kube_scheduler_schedule_attempts_total{job="kube-scheduler"})'
    groups = [{"name": "probe", "rules": [{"alert": "Probe", "expr": expr}]}]
    findings = _unserved_in_rules(groups)
    assert len(findings) == 1
    assert expr in findings[0]
    assert "kube_scheduler_schedule_attempts_total" in findings[0]


def test_each_recorded_product_series_is_served() -> None:
    """Every `record` name in the product rule files is listed in SERVED_SERIES (#9612)."""
    missing = [
        f"{file_key}/{group['name']}: {rule['record']}"
        for file_key, rules in _rule_files().items()
        for group in rules.get("groups", [])
        for rule in group.get("rules", [])
        if rule.get("record") and rule["record"] not in SERVED_SERIES
    ]
    assert missing == []


def test_the_module_docstring_names_each_series_source() -> None:
    """The module docstring names all four sources of series in SERVED_SERIES (#9612)."""
    doc = (__doc__ or "").casefold()
    for source in ("scrape", "opentelemetry collector", "recording rule group", "loki ruler"):
        assert source in doc, f"missing source {source!r} in module docstring"


@pytest.mark.parametrize(
    ("expression", "unserved"),
    [
        ("up == 0", 0),
        ('absent(kube_scheduler_schedule_attempts_total{job="kube-scheduler"})', 1),
        ('{__name__=~"node_.+"} > 0', 1),
    ],
    ids=["served", "k3s-component", "no-metric-name"],
)
def test_the_served_series_check_rejects_what_nothing_serves(
    expression: str, unserved: int
) -> None:
    """Pin the check on literal expressions: an unknown series, and a selector with no name."""
    assert len(_unserved(expression)) == unserved


def test_the_pending_work_series_are_served() -> None:
    """The controller gauge and the record of its Pending sum are series that the server serves
    (#4606)."""
    assert {ARGO_WORKFLOWS_GAUGE, ROADMAP_PENDING_WORK_RECORD} <= SERVED_SERIES


def _alert(group: str, name: str) -> dict[str, Any]:
    """The alert `name` of the rule group `group` of the product rules."""
    for rules in _rule_files().values():
        for candidate in rules["groups"]:
            if candidate["name"] == group:
                (found,) = [rule for rule in candidate["rules"] if rule["alert"] == name]
                return found
    raise ConfigurationError(f"{PRODUCT_RULES_VALUES} holds no rule group {group}")


def _comment_above(text: str, marker: str) -> str:
    """The comment lines that stand directly above `marker` in `text`, as one line."""
    above: list[str] = []
    for line in reversed(text[: text.index(marker)].splitlines()):
        if not line.strip().startswith("#"):
            break
        above.append(line.strip())
    return " ".join(reversed(above))


def test_the_command_failure_rule_counts_error_exits_alone() -> None:
    """DevopsCommandFailuresHigh counts `status="error"` alone, so the verdict exits of `pr
    monitor` and `pr checks` and the usage errors of Typer stay out of it. Its comment states that
    split, because a reader would otherwise take a verdict exit for a command error (#9220)."""
    rule = _alert(DEVOPS_CLI_COMMANDS_GROUP, "DevopsCommandFailuresHigh")
    comment = _comment_above(
        PRODUCT_RULES_VALUES.read_text(encoding="utf-8"),
        f"      - name: {DEVOPS_CLI_COMMANDS_GROUP}",
    )

    assert (
        rule["expr"],
        'status="error"' in rule["expr"],
        [word in comment for word in ("verdict exit", "usage error", 'status="error"')],
    ) == (
        'sum by (job, command) (increase(devops_cli_command_total{status="error"}[1h])) > 1000',
        True,
        [True, True, True],
    )


# The groups whose rules #9201 changed. The check below runs over the real rules of these groups, so
# a new selector of a rule fails it before the deploy, not on a missing series in the cluster.
CHANGED_GROUPS = (
    ROADMAP_SERVICE_TOOLS_GROUP,
    ROADMAP_SERVICE_GROUP,
    AI_SPEND_GROUP,
    VALKEY_CACHE_GROUP,
)


def test_the_changed_groups_select_only_served_series() -> None:
    """Each rule of the groups that #9201 changed selects only series that the stack serves, and
    each group is in the file: a rule over a series nothing serves never fires (#9201)."""
    groups = {group["name"]: group for rules in _rule_files().values() for group in rules["groups"]}
    assert [name for name in CHANGED_GROUPS if name not in groups] == []
    unserved = [
        finding
        for name in CHANGED_GROUPS
        for rule in groups[name]["rules"]
        for finding in _unserved(rule["expr"])
    ]
    assert unserved == []


@cache
def _alerting_rows() -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Each body row of the Alerting table of `k8s/README.md`: its source line, and its cells as
    the GFM table rule of markdown-it-py renders them. The rule keeps as many cells of a row as
    the header has, and drops the rest."""
    text = K8S_README.read_text(encoding="utf-8")
    lines = text.splitlines()
    nodes = SyntaxTreeNode(MarkdownIt("commonmark").enable("table").parse(text)).children
    heading = next(
        index
        for index, node in enumerate(nodes)
        if node.tag == "h2" and node.children[0].content == "Alerting"
    )
    table = next(node for node in nodes[heading:] if node.type == "table")
    (body,) = [node for node in table.children if node.type == "tbody"]
    return tuple(
        (
            lines[row.map[0]] if row.map else "",
            tuple(cell.children[0].content for cell in row.children),
        )
        for row in body.children
    )


def test_each_row_of_the_alerting_table_renders_every_cell() -> None:
    """GFM drops a cell past the last column of the header, so a reader does not see it (#5338).
    A row renders every cell when its source line ends with its last rendered cell."""
    rows = _alerting_rows()
    dropped = [
        cells[0]
        for line, cells in rows
        if not line.rstrip().removesuffix("|").rstrip().endswith(cells[-1])
    ]
    assert rows
    assert dropped == []


@pytest.mark.live("promtool")
def test_promtool_accepts_every_alert_rule(tmp_path: Path) -> None:
    """`promtool check rules` accepts each rule file of the product values, with each expression
    and each annotation template (#2472, #5292), and `promtool test rules` passes each file of
    `PROMTOOL_UNIT_TESTS` (#5999, #4566)."""
    rule_files = _rule_files()
    paths = []
    for key, rules in rule_files.items():
        path = tmp_path / key
        path.write_text(yaml.safe_dump(rules), encoding="utf-8")
        paths.append(path)
    result = promtool("check", "rules", *paths)
    assert (len(paths) > 0, result.returncode) == (True, 0), result.stdout + result.stderr

    for group_name, rule_tests in PROMTOOL_UNIT_TESTS:
        _assert_rule_fixture_has_cases(rule_tests)
        expected_names = (group_name,) if isinstance(group_name, str) else group_name
        groups = [
            group
            for rules in rule_files.values()
            for group in rules["groups"]
            if group["name"] in expected_names
        ]
        assert len(groups) == len(expected_names), group_name
        unit_tests = yaml.safe_load(rule_tests.read_text(encoding="utf-8"))
        (rule_file,) = unit_tests["rule_files"]
        (tmp_path / rule_file).write_text(yaml.safe_dump({"groups": groups}), encoding="utf-8")
        copy = tmp_path / rule_tests.name
        copy.write_text(rule_tests.read_text(encoding="utf-8"), encoding="utf-8")
        unit_result = promtool("test", "rules", copy)
        assert unit_result.returncode == 0, unit_result.stdout + unit_result.stderr


@pytest.mark.parametrize(("group", "rule_tests"), RULE_GROUP_TESTS, ids=RULE_TEST_IDS)
def test_no_promtool_case_evaluates_more_rounds_than_the_budget(
    group: str, rule_tests: Path
) -> None:
    """Each case of a file of promtool unit tests ends within `MAX_PROMTOOL_ROUNDS` evaluations
    of its group (#4456): its last `eval_time` over the `evaluation_interval` of the file."""
    unit_tests = yaml.safe_load(rule_tests.read_text(encoding="utf-8"))
    step = parse_duration(str(unit_tests.get("evaluation_interval", "1m")))
    rounds = {
        test["name"]: max(
            parse_duration(str(case["eval_time"]))
            for case in (*test.get("alert_rule_test", []), *test.get("promql_expr_test", []))
        )
        / step
        for test in unit_tests["tests"]
    }
    assert {name: n for name, n in rounds.items() if n > MAX_PROMTOOL_ROUNDS} == {}, group


# A Sloth `prometheus/v1` spec of one SLO, in the shape that `k8s/devops/monitoring/slos/` holds
# (#4709): the service of the catalog, one SLO with its objective, and the two event queries of its
# SLI over the `{{.window}}` placeholder. The renderer of the SLO groups is new in #4709, so each
# test below imports the function it calls when it runs.
SLO_SPEC = """\
version: "prometheus/v1"
service: roadmap-service
slos:
  - name: rounds
    objective: 99
    description: The rounds of a row that end well.
    sli:
      events:
        error_query: sum by (repo, row) (increase(devops_cli_service_jobs_total{result="error"}[{{.window}}]))
        total_query: sum by (repo, row) (increase(devops_cli_service_jobs_total{result=~"success|error"}[{{.window}}]))
    alerting:
      name: RoadmapServiceRounds
"""
# The spec of a service whose SLI groups by no label, as the requests of the LLM gateway do: the
# total query is a bare `sum`.
SLO_SPEC_WITHOUT_GROUPING = """\
version: "prometheus/v1"
service: llm-gateway
slos:
  - name: requests
    objective: 99.5
    description: The requests of the LLM gateway that succeed.
    sli:
      events:
        error_query: sum(increase(litellm_proxy_failed_requests_metric_total[{{.window}}]))
        total_query: sum(increase(litellm_proxy_total_requests_metric_total[{{.window}}]))
    alerting:
      name: LlmGatewayRequests
"""


def _slo_specs(
    tmp_path: Path, text: str = SLO_SPEC, stem: str = "roadmap-service-rounds"
) -> list[SloSpec]:
    """Write one spec of `text` as `<stem>.yaml` in `tmp_path` and load the folder."""
    from devops_cli.prometheus.slo_specs import load_slo_specs

    (tmp_path / f"{stem}.yaml").write_text(text, encoding="utf-8")
    return load_slo_specs(tmp_path)


def test_slo_rules_module_and_old_renderer_symbols_are_gone() -> None:
    """The in-repo rule renderer and `devops_cli.prometheus.slo_rules` are removed (#7504)."""
    import importlib.util

    import devops_cli.prometheus as prometheus_pkg

    assert importlib.util.find_spec("devops_cli.prometheus.slo_rules") is None
    for forbidden in (
        "render_slo_groups",
        "_ratio_rule",
        "_alert_rule",
        "_constant_rule",
        "_event_guard",
        "write_slo_groups",
    ):
        assert not hasattr(prometheus_pkg, forbidden)
        for mod_name in ("slo_specs", "slo_burn_rates", "slo_render"):
            mod = importlib.import_module(f"devops_cli.prometheus.{mod_name}")
            assert not hasattr(mod, forbidden), f"{mod_name} must not define {forbidden}"


def test_slo_specs_and_burn_rate_modules_expose_sloth_records_and_dashboard_rows() -> None:
    """`slo_specs` holds the Sloth recording rules and `slo_burn_rates` backs the dashboard (#7504)."""
    from devops_cli.grafana import service_dashboard
    from devops_cli.prometheus import slo_burn_rates, slo_specs

    assert (slo_specs.SLO_WINDOW_DAYS, slo_burn_rates.SLO_MIN_EVENTS) == (28, 20)
    assert service_dashboard.SLO_BURN_RATE_ROWS is slo_burn_rates.SLO_BURN_RATE_ROWS
    for required_record in (
        "slo:sli_error:ratio_rate4w",
        "slo:current_burn_rate:ratio",
        "slo:period_burn_rate:ratio",
        "slo:period_error_budget_remaining:ratio",
        "sloth_slo_info",
    ):
        assert required_record in slo_specs.SLO_RECORD_NAMES
    assert [
        (row.long_window, row.short_window, str(row.burn_rate))
        for row in slo_burn_rates.SLO_BURN_RATE_ROWS
    ] == [("1h", "5m", "13.44"), ("6h", "30m", "5.6"), ("1d", "2h", "2.8"), ("3d", "6h", "0.93")]


def test_the_runner_jobs_duration_sli_counts_only_the_jobs_that_ended_in_the_window() -> None:
    """The two event queries of the `runner-jobs/duration` SLO compare each Job's completion time
    with the start of the window, so a slow Job that still exists outside it adds no event to
    either side (#10339)."""
    from devops_cli.prometheus.slo_specs import load_slo_spec

    spec = load_slo_spec(SLO_RUNNER_JOBS_DURATION_SPEC)
    in_window = (
        "last_over_time(kube_job_status_completion_time{job_name=~"
        '"(devops-cli-(implement|runner|fix-checks|fix-conflict|docs-audit|infra-plan'
        '|infra-apply)-.+|review-[0-9]+-[0-9a-f]+)"}[{{.window}}]) >= time() - {{.window}}'
    )
    assert (spec.sloth_id, in_window in spec.error_query, in_window in spec.total_query) == (
        "runner-jobs-duration",
        True,
        True,
    )


# A range selector of `increase()` or `last_over_time()`: the function, and the modifier after it.
_EVENT_RANGE = re.compile(
    r'\b(increase|last_over_time)\((?:[^()"]|"(?:[^"\\]|\\.)*")*\[[^\]]+\]([^()]*)\)'
)


@pytest.mark.live("promtool")
def test_an_event_count_query_counts_each_pod_once(tmp_path: Path) -> None:
    """`event_count_query` fills the window of each shipped SLO query and makes each `increase()`
    range `anchored`, so 14 sweep pods that each send 0 and 1 and end are 14 events, and 1 of them
    that failed is 1 failed event. The bare range of the spec gives 21 and 1.5, and 1.5 rounds to
    the 2 failed events of an incident (#11126). A `last_over_time()` range stays bare, because
    Prometheus refuses the modifier there."""
    from devops_cli.prometheus.slo_specs import event_count_query, load_slo_specs

    specs = {spec.sloth_id: spec for spec in load_slo_specs(SLO_SPECS)}
    queries = {
        (sloth_id, side): event_count_query(template, "3h")
        for sloth_id, spec in specs.items()
        for side, template in (("error", spec.error_query), ("total", spec.total_query))
    }
    ranges = {
        (key, *found) for key, query in queries.items() for found in _EVENT_RANGE.findall(query)
    }

    assert {key for key, *_ in ranges} == set(queries)
    assert {(function, modifier) for _, function, modifier in ranges} == {
        ("increase", " anchored"),
        ("last_over_time", ""),
    }
    assert [key for key, query in queries.items() if ".window" in query] == []

    pods = [
        {
            "series": "devops_cli_service_jobs_total{"
            f'job="roadmap-sweep", instance="pod-{pod}", repo="example/app", row="refine", '
            f'result="{"error" if pod == 0 else "success"}"}}',
            "values": f"_x{pod * 10 + 1} 0 1",
        }
        for pod in range(14)
    ]
    counts = {"error": 1, "total": 14}
    cases = tmp_path / "event-counts.yaml"
    cases.write_text(
        yaml.safe_dump(
            {
                "evaluation_interval": "1m",
                "tests": [
                    {
                        "interval": "1m",
                        "input_series": pods,
                        "promql_expr_test": [
                            {
                                "expr": queries["roadmap-service-rounds", side],
                                "eval_time": "175m",
                                "exp_samples": [
                                    {"labels": '{repo="example/app", row="refine"}', "value": count}
                                ],
                            }
                            for side, count in counts.items()
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    result = promtool("test", "rules", cases)
    assert result.returncode == 0, result.stdout + result.stderr


def test_sloth_generate_command_names_spec_period_and_output(tmp_path: Path) -> None:
    """`sloth_generate_command` builds `sloth generate` with the 28-day period, and with the period
    record that divides the events of the period (#7504, #10470)."""
    from devops_cli.prometheus.slo_render import sloth_generate_command

    spec = tmp_path / "roadmap-service-rounds.yaml"
    out = tmp_path / "out.yaml"
    cmd = sloth_generate_command(spec, out)

    assert cmd == [
        "sloth",
        "generate",
        "--default-slo-period",
        "28d",
        "--slo-plugins",
        '{"id":"sloth.dev/core/sli_rules/v1","priority":0,"config":{"disableOptimized":true}}',
        "-i",
        str(spec),
        "-o",
        str(out),
    ]


def test_resolve_sloth_binary_refuses_missing_binary_naming_image(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing `sloth` on PATH raises `ConfigurationError` naming `sloth` and devtools image (#7504)."""
    from devops_cli.prometheus import slo_render

    monkeypatch.setattr(slo_render.shutil, "which", lambda _name: None)

    with pytest.raises(ConfigurationError, match=r"sloth.*ghcr\.io/dan-petty/devtools"):
        slo_render.resolve_sloth_binary()


def test_render_sloth_groups_refuses_invalid_spec_naming_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    process_fake: Any,
) -> None:
    """A non-zero `sloth generate` exit raises `ConfigurationError` naming the spec path (#7504)."""
    from devops_cli.prometheus import slo_render
    from tests.support.fakes.process import ProcessAnswer

    spec_path = tmp_path / "broken-slo.yaml"
    spec_path.write_text(SLO_SPEC, encoding="utf-8")
    monkeypatch.setattr(slo_render.shutil, "which", lambda _name: "/usr/local/bin/sloth")
    process_fake.answer(
        ["/usr/local/bin/sloth", "generate"],
        ProcessAnswer(returncode=1, stderr="invalid spec"),
    )

    with pytest.raises(ConfigurationError, match=r"broken-slo\.yaml"):
        slo_render.render_sloth_groups(tmp_path)


def test_outer_grouping_labels_strips_outer_parens_and_excludes_nested_by() -> None:
    """`outer_grouping_labels` strips balanced enclosing parentheses, preserves non-enclosing
    parenthesized sub-expressions, and keeps only outer `by (...)` labels (#9420)."""
    from devops_cli.prometheus.promql import outer_grouping_labels

    assert outer_grouping_labels("count(max by (job_name) (x))") == frozenset()
    assert outer_grouping_labels("(count(max by (job_name) (x)))") == frozenset()
    assert outer_grouping_labels("(sum by (a) (x)) + (sum by (b) (y))") == frozenset()
    assert outer_grouping_labels("sum by (row, repo) (rate(x[5m]))") == frozenset({"row", "repo"})
    assert outer_grouping_labels("(sum by (row) (x))") == frozenset({"row"})


def test_splice_slo_groups_replaces_only_the_text_between_the_markers(tmp_path: Path) -> None:
    """The values file keeps its other groups and keys: `splice_slo_groups` replaces the text
    between the two marker comments, and nothing else (#4709, #7504)."""
    from devops_cli.prometheus.slo_render import (
        SLO_GROUPS_END_MARKER,
        SLO_GROUPS_START_MARKER,
        splice_slo_groups,
    )

    values = tmp_path / "prometheus-rules-values.yaml"
    values.write_text(
        "serverFiles:\n"
        "  devops_cli_alerting_rules.yml:\n"
        "    groups:\n"
        "      - name: roadmap-service\n"
        f"      {SLO_GROUPS_START_MARKER}\n"
        "      - name: stale\n"
        f"      {SLO_GROUPS_END_MARKER}\n"
        "  other.yml:\n"
        "    groups: []\n",
        encoding="utf-8",
    )

    splice_slo_groups(values, [{"name": "sloth-slo-alerts-roadmap-service-rounds", "rules": []}])

    text = values.read_text(encoding="utf-8")
    assert "stale" not in text
    assert yaml.safe_load(text) == {
        "serverFiles": {
            "devops_cli_alerting_rules.yml": {
                "groups": [
                    {"name": "roadmap-service"},
                    {"name": "sloth-slo-alerts-roadmap-service-rounds", "rules": []},
                ]
            },
            "other.yml": {"groups": []},
        }
    }


def test_load_slo_specs_refuses_two_specs_of_one_service_and_name(tmp_path: Path) -> None:
    """Two specs of one service and one SLO name record one series name twice, so the load
    refuses the pair (#4709)."""
    from devops_cli.prometheus.slo_specs import load_slo_specs

    (tmp_path / "first.yaml").write_text(SLO_SPEC, encoding="utf-8")
    (tmp_path / "second.yaml").write_text(SLO_SPEC, encoding="utf-8")

    with pytest.raises(ConfigurationError, match="roadmap-service"):
        load_slo_specs(tmp_path)


def test_load_slo_specs_names_the_field_that_a_spec_does_not_hold(tmp_path: Path) -> None:
    """A spec that holds no total query is refused with its file and the key (#4709)."""
    from devops_cli.prometheus.slo_specs import load_slo_specs

    (tmp_path / "broken.yaml").write_text(
        SLO_SPEC.replace("        total_query:", "        valid_events:"), encoding="utf-8"
    )

    with pytest.raises(ConfigurationError, match="total_query"):
        load_slo_specs(tmp_path)


def test_load_slo_specs_refuses_a_spec_that_holds_two_slos(tmp_path: Path) -> None:
    """A spec holds one SLO: a second one would render a second group of the same file (#4709)."""
    from devops_cli.prometheus.slo_specs import load_slo_specs

    (tmp_path / "two.yaml").write_text(
        SLO_SPEC + "  - name: second\n    objective: 99\n", encoding="utf-8"
    )

    with pytest.raises(ConfigurationError, match="one SLO"):
        load_slo_specs(tmp_path)


def test_a_spec_with_no_alerting_name_names_its_alerts_after_its_file(tmp_path: Path) -> None:
    """A spec that names no `alerting.name` takes the stem of its file (#4709)."""
    text = SLO_SPEC_WITHOUT_GROUPING.replace("    alerting:\n      name: LlmGatewayRequests\n", "")
    (spec,) = _slo_specs(tmp_path, text, "llm-gateway-latency")

    assert spec.alerting_name == "LlmGatewayLatency"


def test_splice_slo_groups_refuses_a_values_file_with_no_marker(tmp_path: Path) -> None:
    """A values file with no marker gets no render: the write names the missing marker (#4709)."""
    from devops_cli.prometheus.slo_render import splice_slo_groups

    values = tmp_path / "values.yaml"
    values.write_text(
        "serverFiles:\n  devops_cli_alerting_rules.yml:\n    groups: []\n", encoding="utf-8"
    )

    with pytest.raises(ConfigurationError, match="BEGIN slo-rules"):
        splice_slo_groups(values, [])


def test_main_writes_the_render_of_a_folder_only_when_it_is_asked(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The module prints the groups without `--write`, and writes them between the markers
    with it (#4709, #7504)."""
    from devops_cli.prometheus import slo_render

    specs = tmp_path / "specs"
    specs.mkdir()
    (specs / "roadmap-service-rounds.yaml").write_text(SLO_SPEC, encoding="utf-8")
    values = tmp_path / "values.yaml"
    values.write_text(
        f"groups:\n  {slo_render.SLO_GROUPS_START_MARKER}\n  {slo_render.SLO_GROUPS_END_MARKER}\n",
        encoding="utf-8",
    )
    rendered = [{"name": "sloth-slo-alerts-roadmap-service-rounds", "rules": []}]
    monkeypatch.setattr(slo_render, "render_sloth_groups", lambda _dir: rendered)
    before = values.read_text(encoding="utf-8")

    slo_render.main([str(specs), str(values)])

    assert values.read_text(encoding="utf-8") == before
    slo_render.main([str(specs), str(values), "--write"])
    assert yaml.safe_load(values.read_text(encoding="utf-8")) == {"groups": rendered}


def _assert_rule_fixture_has_cases(rule_tests: Path) -> None:
    """Fail naming `rule_tests` when the fixture has no `alert_rule_test` or `promql_expr_test`."""
    unit_tests = yaml.safe_load(rule_tests.read_text(encoding="utf-8")) or {}
    groups = unit_tests.get("tests") or []
    has_case = any(
        isinstance(group, dict)
        and (bool(group.get("alert_rule_test")) or bool(group.get("promql_expr_test")))
        for group in groups
    )
    assert has_case, f"{rule_tests}: rule fixture holds no alert_rule_test or promql_expr_test case"


def test_rule_fixture_check_rejects_empty_fixture_with_path(tmp_path: Path) -> None:
    """`promtool test rules` exits 0 on an empty fixture, so the fixture check must reject it
    naming the fixture path (#7314)."""
    empty_tests = tmp_path / "empty_tests.yaml"
    empty_tests.write_text("rule_files: [rules.yml]\ntests: []\n", encoding="utf-8")
    with pytest.raises(AssertionError, match=r"empty_tests\.yaml"):
        _assert_rule_fixture_has_cases(empty_tests)

    no_cases = tmp_path / "no_cases_tests.yaml"
    no_cases.write_text("rule_files: [rules.yml]\ntests:\n  - name: empty\n", encoding="utf-8")
    with pytest.raises(AssertionError, match=r"no_cases_tests\.yaml"):
        _assert_rule_fixture_has_cases(no_cases)


@pytest.mark.parametrize(
    "rule_tests",
    sorted((FIXTURES / "prometheus_rules").glob("*.yaml")),
    ids=lambda path: path.stem,
)
def test_every_rule_fixture_holds_at_least_one_case(rule_tests: Path) -> None:
    """Every rule fixture file in `tests/fixtures/prometheus_rules/` holds at least one case (#7314)."""
    _assert_rule_fixture_has_cases(rule_tests)


def test_every_active_product_alert_has_a_row_in_the_alerting_table() -> None:
    """The real `k8s/README.md` lists each active alert of the real product rules: no gate runs
    `devops k8s check` on this repository, so this test keeps the table complete (#7314)."""
    assert check_alerting_table(K8S / "devops", root=REPO_ROOT, require_files=True) == []
