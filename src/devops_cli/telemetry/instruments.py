"""The counters and histograms devops-cli sends over OTLP (#564).

Every command runs as its own short-lived process, so a counter or histogram cannot keep a
running total. Each observation is sent as a delta, and the collector's `delta_to_cumulative`
processor adds a series' deltas up across processes before Prometheus stores them. A histogram
is exponential, so Prometheus stores it as a native histogram under the instrument's own name,
with no `_bucket`, `_sum` or `_count` series (#792); a dashboard reads it with
`histogram_quantile`, `histogram_avg` and `histogram_count`. Dashboards query only the metrics
defined here; `tests/telemetry/test_telemetry_instruments.py` checks each query.
The series that the Service serves on its `/metrics` route, such as
`devops_cli_service_triggers_total`, are declared in the config constants and are no instrument
of this module. `SERVICE_SERIES_NAMES` holds their names.
"""

from __future__ import annotations

import functools
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from collections.abc import Container, Iterable, Mapping

from devops_cli.config.constants import (
    CONST_METRIC_LABEL_MAX_LENGTH,
    CONST_METRIC_LABEL_OTHER,
    CONST_METRIC_LABEL_UNSAFE_RE,
    CONST_SERVICE_METRIC_BUDGET_LIMIT,
    CONST_SERVICE_METRIC_BUDGET_SPENT,
    CONST_SERVICE_METRIC_FIX_CHECKS_JOBS,
    CONST_SERVICE_METRIC_IMPLEMENT_CONSECUTIVE_FAILURES,
    CONST_SERVICE_METRIC_IMPLEMENT_FAILURES,
    CONST_SERVICE_METRIC_IMPLEMENT_HOLD_START,
    CONST_SERVICE_METRIC_IMPLEMENT_JOBS,
    CONST_SERVICE_METRIC_IMPLEMENT_REPAIR_ROUNDS,
    CONST_SERVICE_METRIC_IMPLEMENT_TOKENS,
    CONST_SERVICE_METRIC_JOB_CREATE_REFUSED,
    CONST_SERVICE_METRIC_JOB_RETRY_AFTER_SECONDS,
    CONST_SERVICE_METRIC_JOB_SUSPENDED,
    CONST_SERVICE_METRIC_JOBS,
    CONST_SERVICE_METRIC_ROADMAP_ITEMS_CLOSED,
    CONST_SERVICE_METRIC_STAGE_JOBS,
    CONST_SERVICE_METRIC_TRIGGERS,
    CONST_SERVICE_METRIC_WEBHOOK_DELIVERIES,
    CONST_SERVICE_METRIC_WEBHOOK_DELIVERY_FAILURES,
)
from devops_cli.exceptions.validation import ValidationError


class InstrumentKind(StrEnum):
    """How a metric accumulates."""

    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"


@dataclass(frozen=True)
class Instrument:
    """A metric devops-cli sends, named as Prometheus stores it."""

    name: str
    kind: InstrumentKind
    unit: str
    description: str


COMMAND_TOTAL = Instrument(
    "devops_cli_command_total",
    InstrumentKind.COUNTER,
    "1",
    "Commands run, by command, status, severity, caller and version. The status is ok, verdict for "
    "a command that reports a check result, usage for a usage error of Typer, error, or terminated "
    "for a command that SIGTERM ends with the default action (#9219, #9220). The severity is ok, "
    "warning for a run that logged a record at WARNING, handled_error for a usage error, an exit "
    "that the command printed itself, a DevOpsCLIError or a terminated command, or "
    "unhandled_error for an exception that no code expected (#10631). The caller is "
    "person, agent, service, ci or mcp, and the version is the release of the running build",
)
COMMAND_DURATION = Instrument(
    "devops_cli_command_duration_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Command wall time, by command",
)
USAGE_ERROR_TOTAL = Instrument(
    "devops_cli_usage_error_total",
    InstrumentKind.COUNTER,
    "1",
    "Usage errors of the CLI, by kind (such as unknown_command or unknown_option), command path below devops and caller: person, agent, service, ci or mcp",
)
HELP_REQUESTS_TOTAL = Instrument(
    "devops_cli_help_requests_total",
    InstrumentKind.COUNTER,
    "1",
    "Help requests of the CLI for a leaf command (-h or --help), by command path below devops and caller: person, agent, service, ci or mcp. The help of a group, such as devops -h or devops gh -h, or of a group with no command, does not count: it starts with no telemetry (#5450)",
)
SUBCOMMAND_DURATION = Instrument(
    "devops_cli_subcommand_duration_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Sub-command wall time, by command group, sub-command (the command path below devops, such as "
    "pr threads reply), status and caller. The status is ok, verdict for a command that reports a "
    "check result, usage for a usage error of Typer, or error. The caller is person, agent, service, ci or "
    "mcp",
)
SUBPROCESS_DURATION = Instrument(
    "devops_cli_subprocess_duration_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Wall time of a program that devops-cli ran, by program, op (bounded git or gh operation, or "
    "other) and status: ok or error",
)
TELEMETRY_TESTS_TOTAL = Instrument(
    "devops_cli_telemetry_tests_total",
    InstrumentKind.COUNTER,
    "1",
    "Test points that devops telemetry test sent, to show that metrics reach the collector",
)
REVIEW_DURATION = Instrument(
    "devops_cli_review_duration_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Review wall time, by target type",
)
FINDINGS_TOTAL = Instrument(
    "devops_cli_findings_total",
    InstrumentKind.COUNTER,
    "1",
    "Review findings, by producer, severity and status",
)
DOCS_FINDINGS_TOTAL = Instrument(
    "devops_cli_docs_findings_total",
    InstrumentKind.COUNTER,
    "1",
    "Documentation and Pages finding actions reconciled, by repo, row, check and action",
)
AI_CALL_PATH_CHAT: Final[str] = "llm_client_chat"
AI_CALL_PATH_STREAM: Final[str] = "llm_client_stream"
AI_CALL_PATH_PYDANTIC_AI: Final[str] = "pydantic_ai"
AI_CALL_PATH_EMBEDDINGS: Final[str] = "embeddings"
AI_CALL_PATH_KILO_CLI: Final[str] = "kilo_cli"
AI_CALL_PATHS: Final[tuple[str, ...]] = (
    AI_CALL_PATH_CHAT,
    AI_CALL_PATH_STREAM,
    AI_CALL_PATH_PYDANTIC_AI,
    AI_CALL_PATH_EMBEDDINGS,
    AI_CALL_PATH_KILO_CLI,
)


def validate_ai_call_path(call_path: str) -> str:
    """Return ``call_path`` when it is in ``AI_CALL_PATHS``, else raise ``ValidationError`` (#9133)."""
    if call_path not in AI_CALL_PATHS:
        from devops_cli.exceptions.validation import ValidationError

        allowed = ", ".join(AI_CALL_PATHS)
        raise ValidationError(
            f"Unknown AI call_path {call_path!r}; expected one of: {allowed}",
            field="call_path",
        )
    return call_path


AI_REQUESTS_TOTAL = Instrument(
    "devops_cli_ai_requests_total",
    InstrumentKind.COUNTER,
    "1",
    "LLM calls and embedding requests, by operation (chat or embeddings), provider, model, server, "
    "serving backend, whether the cache answered, call_path (llm_client_chat, llm_client_stream, "
    "pydantic_ai, embeddings or kilo_cli), request_type: the kind of call, such as judge or "
    "agent_run, and row: the job row that sent the request",
)
AI_TOKENS_TOTAL = Instrument(
    "devops_cli_ai_tokens_total",
    InstrumentKind.COUNTER,
    "1",
    "LLM and embedding tokens, by operation (chat or embeddings), type (prompt or completion), "
    "provider, model, server, backend, request_type: the kind of call, such as judge or agent_run, "
    "row and local: true when a local model ran them",
)
AI_SPEND_USD_TOTAL = Instrument(
    "devops_cli_ai_spend_usd_total",
    InstrumentKind.COUNTER,
    "USD",
    "Approximate LLM and embedding spend, by operation, provider, model, server, backend, "
    "request_type: the kind of call, such as judge or agent_run, and row. "
    "Each request that a model answers adds to it, and a local request adds 0. A hosted gateway "
    "call is priced at the deployment model that the gateway names, and its model label is the "
    "model that the client asked for, such as the route name. A prompt token that the provider "
    "read from its cache costs the cached input rate of the model",
)
AI_MODEL_ANSWERS_TOTAL = Instrument(
    "devops_cli_ai_model_answers_total",
    InstrumentKind.COUNTER,
    "1",
    "Model replies of an agent run, one for each model request, by the model that the client asked "
    "for (asked), the model that the reply names (answered), the deployment model that the gateway "
    "names, else the reply group (served), whether they differ (fallback: true "
    "when a gateway fallback answered) and the job row that sent the request (row). A slot that "
    "reads one model while another answers shows as fallback true",
)
AI_JSON_REPAIRS_TOTAL = Instrument(
    "devops_cli_ai_json_repairs_total",
    InstrumentKind.COUNTER,
    "1",
    "LLM JSON replies repaired after strict parsing failed, by entry point source",
)
AI_GATEWAY_SLOT_WAIT = Instrument(
    "devops_cli_ai_gateway_slot_wait_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Time a chat call to the LLM gateway waited in this process for one of the gateway's backend "
    "slots, by outcome: ok once it held one, or timeout",
)
AI_OLLAMA_SLOT_WAIT = Instrument(
    "devops_cli_ai_ollama_slot_wait_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Time a call to Ollama waited in this process for a slot on one of its nodes, by priority "
    "(high, normal or as_available) and outcome: ok once it held one, or timeout",
)
AI_MODEL_CALL_SLOT_WAIT = Instrument(
    "devops_cli_ai_model_call_slot_wait_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Time a model call of the roadmap Service waited in its process for a model call slot of its "
    "tier, by tier (local or hosted) and outcome: ok once it held one, or timeout",
)
AI_MODEL_CALL_SLOT_WAITING = Instrument(
    "devops_cli_ai_model_call_slot_waiting",
    InstrumentKind.GAUGE,
    "1",
    "Model calls of the roadmap Service that wait in its process for a model call slot, by tier "
    "(local or hosted)",
)
AI_CHAT_DURATION = Instrument(
    "devops_cli_ai_chat_duration_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "LLM chat call wall time, by provider and model, from the request to the reply. A gateway "
    "call's time includes its wait for a backend slot",
)
AI_STRUCTURED_ATTEMPTS_TOTAL = Instrument(
    "devops_cli_ai_structured_attempts_total",
    InstrumentKind.COUNTER,
    "1",
    "Structured-output attempts, by model and outcome: valid when the reply matched its schema, "
    "else invalid. Each invalid attempt but the last is retried",
)
AI_PREWARMS_TOTAL = Instrument(
    "devops_cli_ai_prewarms_total",
    InstrumentKind.COUNTER,
    "1",
    "devops ai prewarm runs, by model (a model that no server reports shows as other), evict "
    "(true when the run unloaded the model) and outcome: ok or failed",
)
AI_GATEWAY_PROBE_DURATION = Instrument(
    "devops_cli_ai_gateway_probe_duration_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Time a health probe of the LLM gateway took",
)
AI_GATEWAY_HEALTHY = Instrument(
    "devops_cli_ai_gateway_healthy",
    InstrumentKind.GAUGE,
    "1",
    "Whether the last health probe of the LLM gateway passed: 1, or 0",
)
AI_GATEWAY_FAILOVERS_TOTAL = Instrument(
    "devops_cli_ai_gateway_failovers_total",
    InstrumentKind.COUNTER,
    "1",
    "Failovers of a gateway model alias to its fallback, by virtual model and simulate: true "
    "for a simulated failover",
)
AI_CAPABILITY_GATE_TOTAL = Instrument(
    "devops_cli_ai_capability_gate_total",
    InstrumentKind.COUNTER,
    "1",
    "Failovers to a model below the capability tier of their role, by role, model and decision: "
    "rejection when the gate refused it, or override when --force let it through",
)
AI_LENS_TOTAL = Instrument(
    "devops_cli_ai_lens_total",
    InstrumentKind.COUNTER,
    "1",
    "Persona lens selections, by caller (chat), lens (one of the six Persona values or none) and "
    "source: flag, rule or default",
)
LENS_COUNTER_CALLERS: Final[tuple[str, ...]] = ("chat",)
LENS_COUNTER_LENSES: Final[tuple[str, ...]] = (
    "devsecops",
    "architect",
    "pm",
    "auditor",
    "qa",
    "challenger",
    "none",
)
LENS_COUNTER_SOURCES: Final[tuple[str, ...]] = ("flag", "rule", "default")
RAG_QUERY_DURATION = Instrument(
    "devops_cli_rag_query_duration_ms",
    InstrumentKind.HISTOGRAM,
    "ms",
    "RAG retrieval time, by stage: embedding, search, ranking, rerank, or total for the whole query",
)
RAG_RERANK_TOTAL = Instrument(
    "devops_cli_rag_rerank_total",
    InstrumentKind.COUNTER,
    "1",
    "Gateway cross-encoder rerank calls, by outcome: ok or fallback",
)
QDRANT_RETRIES_TOTAL = Instrument(
    "devops_cli_qdrant_retries_total",
    InstrumentKind.COUNTER,
    "1",
    "Qdrant requests retried after a transient error, by operation and error type",
)
GITHUB_REQUESTS_TOTAL = Instrument(
    "devops_cli_github_requests_total",
    InstrumentKind.COUNTER,
    "1",
    "GitHub requests the rate limiter paced, each attempt and retry once, by resource, method, "
    "status, repo and row. The resource is the rate limit resource the request spends, such as "
    "core, graphql or search. The method is the HTTP method; a GraphQL request is a POST, and a gh "
    "command other than gh api is a POST when it writes and a GET when it reads. The status is the "
    "HTTP status of the answer, such as 200 or 304. It is none for a gh command or for an attempt "
    "that got no answer. The repo is the repository whose work sent the request, and the row is "
    "the job row that sent it, such as intake, refine or implement, or sweep for the own requests "
    "of a sweep (#6012, #11663). Each is other when the process that sends the request enters no "
    "scope that names it. A gh command and a request of the GitHub session both count. "
    "A gh command counts once, also when gh reads many pages for it; devops gh api --paginate "
    "reads a REST GET through the GitHub session, so each page counts. "
    "The counter holds every attempt. The request budget of the Service leaves out the attempts "
    "with status 304, as GitHub does not count them against its rate limit",
)
GITHUB_THROTTLE_WAIT = Instrument(
    "devops_cli_github_throttle_wait_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Time devops-cli waited before it sent a refused GitHub request again, by resource: one "
    "observation for each throttle. GitHub refused the request with a rate limit, or the GitHub "
    "session got a 5xx for a read or a safe write, or the reply of a safe write ended early and the "
    "read-back showed that GitHub did not apply the write",
)
GITHUB_GRAPHQL_POINTS_TOTAL = Instrument(
    "devops_cli_github_graphql_points_total",
    InstrumentKind.COUNTER,
    "1",
    "GraphQL points that GitHub reported each answer cost in its rateLimit field, by row (#9216)",
)
GITHUB_PACE_WAIT_SECONDS = Instrument(
    "devops_cli_github_pace_wait_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Seconds that GitHubRateLimiter.acquire slept to pace a GitHub request, by resource and row "
    "(0 included; #9216)",
)
GITHUB_LEDGER_LOCK_WAIT_SECONDS = Instrument(
    "devops_cli_github_ledger_lock_wait_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Seconds spent waiting to enter the GitHub quota ledger file lock, by operation and row (#9216)",
)
GITHUB_SESSION_REQUEST_SECONDS = Instrument(
    "devops_cli_github_session_request_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Seconds that one SessionGitHubAPI HTTP request attempt took, by resource, method, and row (#9216)",
)
SERVICE_BUDGET_WAIT_SECONDS = Instrument(
    "devops_cli_service_budget_wait_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Seconds that RequestWindows.admit took to admit a GitHub request, including state writes, "
    "by repo and row (#9216)",
)
GITHUB_RATE_LIMIT_LIMIT = Instrument(
    "devops_cli_github_rate_limit_limit",
    InstrumentKind.GAUGE,
    "1",
    "GitHub API rate-limit ceiling reported by GitHub for the active identity, by resource",
)
GITHUB_RATE_LIMIT_REMAINING = Instrument(
    "devops_cli_github_rate_limit_remaining",
    InstrumentKind.GAUGE,
    "1",
    "GitHub API rate-limit requests or points remaining in the active window, by resource",
)
GITHUB_RATE_LIMIT_USED = Instrument(
    "devops_cli_github_rate_limit_used",
    InstrumentKind.GAUGE,
    "1",
    "GitHub API rate-limit requests or points spent in the active window, by resource "
    '(ADR 0026 trigger: one hour above 2,500 on devops_cli_github_rate_limit_used{resource="graphql"} for one job)',
)
GITHUB_RATE_LIMIT_RESET = Instrument(
    "devops_cli_github_rate_limit_reset_seconds",
    InstrumentKind.GAUGE,
    "s",
    "Unix epoch time when the active GitHub API rate-limit window resets, by resource",
)
WEB_SEARCHES_TOTAL = Instrument(
    "devops_cli_web_searches_total",
    InstrumentKind.COUNTER,
    "1",
    "Web search attempts, by the provider that ran (the backend, or none) and the result: ok for a "
    "provider that returned hits, empty for one that returned none, the HTTP status of a provider "
    "that refused the search, such as 402 when the account has no credits or 429 at its rate "
    "limit, degraded for a reply that the provider could not read, error for a provider that "
    "did not answer, refused for a query that the guard stopped or an address that the egress check refused, and exhausted for a search that "
    "no provider answered. The backend of the last two is none",
)
PAGE_TEXT_FETCHES_TOTAL = Instrument(
    "devops_cli_page_text_fetches_total",
    InstrumentKind.COUNTER,
    "1",
    "Page text fetches through the browser server, by result: ok, the HTTP error status that the "
    "page answered with, such as 404, or error for a fetch that got no page, such as a server that "
    "gives no browser, a name that does not resolve, a timeout or a page that ended on an address "
    "that is not public. A page URL that the client refuses before it connects does not count",
)
ROADMAP_REFINE_COMMENTS_CAPPED_TOTAL = Instrument(
    "devops_cli_roadmap_refine_comments_capped_total",
    InstrumentKind.COUNTER,
    "1",
    "Refine comments that the cap on refine's comments on one item in 24 hours stopped: one "
    "count for each newest comment on an item that the cap left with no answer. The item waits "
    "on a person and takes no place under the round's limit. A later round that finds no newer "
    "comment on the item does not count it again",
)
ROADMAP_COMMENT_REPEATS_REFUSED_TOTAL = Instrument(
    "devops_cli_roadmap_comment_repeats_refused_total",
    InstrumentKind.COUNTER,
    "1",
    "Comments of a roadmap job that the store did not post, by row: the same text, with its "
    "commits, digests and run IDs left out, is in the job's trailing run of comments on the item "
    "and is less than 7 days old. The label row names the job: retitle, refine, alternatives, "
    "intake, stage, implement, review or resolve, so the counter has at most 8 series",
)
ROADMAP_RECORD_REPAIRS_TOTAL = Instrument(
    "devops_cli_roadmap_record_repairs_total",
    InstrumentKind.COUNTER,
    "1",
    "Repairs of lost job record marks in the GitHub store after a parallel write, by method and mark. "
    "A repair reads the issue again, merges the missing mark, and writes again",
)
ROADMAP_RECORD_LOST_EDIT_TOTAL = Instrument(
    "devops_cli_roadmap_record_lost_edit_total",
    InstrumentKind.COUNTER,
    "1",
    "Edits of a person to the text outside an issue's job record block that the store restored after an update",
)
ROADMAP_ALTERNATIVES_TOTAL = Instrument(
    "devops_cli_roadmap_alternatives_total",
    InstrumentKind.COUNTER,
    "1",
    "Checks of open items for an open tool that covers them, by verdict: covers, partly, none, "
    "not-applicable, rejected or in-use. One count for each check that the alternatives job writes "
    "to an item. A check that fails, or that the job skips because a person changed the item, "
    "counts nothing",
)
ROADMAP_ALTERNATIVES_UNCHECKED_ITEMS = Instrument(
    "devops_cli_roadmap_alternatives_unchecked_items",
    InstrumentKind.GAUGE,
    "1",
    "Open items that the alternatives check can take and has not checked, by repo. An item in "
    "the retry delay after a failed check counts. An item in progress or from an author with no "
    "write access does not. The Service sends it at the start of each round of the check",
)
ROADMAP_ALTERNATIVES_OLDEST_CHECK_AGE = Instrument(
    "devops_cli_roadmap_alternatives_oldest_check_age_seconds",
    InstrumentKind.GAUGE,
    "s",
    "Age of the oldest alternatives check among the items that the check can take, by repo. The "
    "age is the time since the check was written. Not sent while no such item has a check",
)
ROADMAP_CONFLICTED_PULLS = Instrument(
    "devops_cli_roadmap_conflicted_pulls",
    InstrumentKind.GAUGE,
    "1",
    "Open ready delivery pull requests that GitHub reports with merge conflicts against the "
    "default branch, by repo. The Service sends it at the end of each round of the row "
    "watch. A pull request whose mergeable state GitHub has not computed does not count",
)
ROADMAP_ALTERNATIVES_SEARCHES = Instrument(
    "devops_cli_roadmap_alternatives_searches",
    InstrumentKind.HISTOGRAM,
    "1",
    "Web searches that a provider answered for one alternatives check, by verdict. One observation "
    "for each check that the alternatives job writes. A search that no provider answered does not "
    "count. A check that the job skips for its item class runs no search and observes 0",
)
ROADMAP_PAGE_FETCHES_TOTAL = Instrument(
    "devops_cli_roadmap_page_fetches_total",
    InstrumentKind.COUNTER,
    "1",
    "Calls of the tool fetch_page in refine's investigation, in the alternatives check, and in stage research, by "
    "toolset (refine, alternatives or stage) and result: ok for a page whose text the tool returned, "
    "refused for a URL that the tool refused before any request (not https, not returned by a "
    "search or a trusted tool, not named by the item text, or not on a public host), limit for a "
    "call over the limit of fetches for one item, and error for a fetch that failed. A refused "
    "call also has the label source: comment for a URL that a trusted comment of the item names, "
    "else other. The fetches that reach the browser server also count in "
    "devops_cli_page_text_fetches_total",
)
PROJECT_REVIEW_NARRATIVE_TOTAL = Instrument(
    "devops_cli_project_review_narrative_total",
    InstrumentKind.COUNTER,
    "1",
    "Project review narrative runs, by result (`model` when validated prose is kept, `fallback` when data-only prose is used).",
)
ROADMAP_STAGE_TOTAL = Instrument(
    "devops_cli_roadmap_stage_total",
    InstrumentKind.COUNTER,
    "1",
    "Items that a stage round handled, one count for each item, by repository, result, "
    "size_bucket (s, m, l, xl, or none), and item_class (CONST_BRANCH_TYPES, default chore): staged for an item "
    "written as a branch and a draft pull request, failed for an item that failed in the plan or in the writes, "
    "degenerate for an item whose plan reply was a placeholder in every text (the job sent no "
    "second request), and skipped for an item the job left out with a reason. The label reason "
    "names the rule of a skipped item, such as title_type, held, failed_lately, queue_full, "
    "returned or rejected, and is none for the other results. A plan with no write counts nothing",
)
DECISION_POINT_TOTAL = Instrument(
    "devops_cli_decision_point_total",
    InstrumentKind.COUNTER,
    "1",
    "Decisions of a registered decision point (ADR 0044, #4847), by point, resolver (rule, model or "
    "fallback), band (continue, review or flag, or none for a fallback) and mode (shadow, rule or on). "
    "A point in the mode off, and a point with no rule while ai.decision_model is empty, count "
    "nothing. A point writes only the resolvers that it has: one resolver besides the fallback "
    "gives 8 series, a rule and a model give 14 across shadow and on, and a point that supports "
    "rule mode adds 4 series (18 total). The registry refuses a catalogue of more "
    "than 128 series, from ADR 0044 section 7 (60 for the first catalogue, 24 for the three "
    "brain.* points and 8 for resolve.question_class) and 36 for the three soft-cap points "
    "implement.repair_rounds, fix_conflict.soft_cap_rounds and refine.max_tries (12 series each, "
    "#9116). The registry holds "
    "alternatives.reply_fixable (8 series), alternatives.adr_conflict_asked (8 series), brain.reference_relevance (8 "
    "series) and intake.proposal (14 series). The "
    "decision record and the outcome record of each decision are log lines that share an "
    "identifier, and their join gives the false-clear rate of a point. The Service sends a zero "
    "sample of each label set of the registry when it starts, so the rule "
    "RoadmapServiceDecisionFallbackHigh reads a series before the first decision (#10779)",
)
DECISION_POINT_DURATION = Instrument(
    "devops_cli_decision_point_duration_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Seconds from the request of a decision to its answer, by point and resolver (rule, model or "
    "fallback). One observation for each decision of a point in the modes shadow and on. A point "
    "adds at most 3 series, one for each resolver of its chain",
)
DECISION_POINT_FAILED_TOTAL = Instrument(
    "devops_cli_decision_point_failed_total",
    InstrumentKind.COUNTER,
    "1",
    "Requests of a decision point that failed, by point and error: timeout, model_error, parse, "
    "secret, no_cuts, model_mismatch or other. One count for each failed request. A point adds at "
    "most 7 series",
)
ROADMAP_TOOL_CALLS_TOTAL = Instrument(
    "devops_cli_roadmap_tool_calls_total",
    InstrumentKind.COUNTER,
    "1",
    "Tool calls of roadmap agentic workflows, by tool, row, toolset, outcome, error_class and "
    "severity. The severity is ok for the outcomes ok and empty, handled_error for a refusal or a "
    "designed failure, and unhandled_error for the error_class model_error or output_cap, where "
    "the tool raised (#10631); a tool call has no warning level. "
    "The outcome ok is a call that gave its result. The outcome empty is a call that ran and "
    "found nothing, such as a search with no match, a missing path at the commit, or a shell "
    "call whose commands other than cd are each grep, rg, test or diff and that exits 1. The "
    "outcome error is a call that could not "
    "run or got no answer, and refused is a call stopped by shell policy. The error_class is one "
    "of the closed set: none, refused, exit_nonzero, timeout, output_cap, invalid_args, "
    "model_error, cli_usage, index_unavailable, fetch_failed or fetch_limit. The last three are "
    "handled classes of normal work: the research index is down, a page fetch failed, or the "
    "fetch limit of the item is reached; RoadmapToolErrorsRise leaves them out. A call of the persistent shell tool also carries command_class, "
    "with the value of the fixed list of devops_cli_roadmap_shell_calls_total. No argument is a "
    "label. Each planner run adds 0 for every tool of its toolset before its first model request.",
)
ROADMAP_SHELL_CALLS_TOTAL = Instrument(
    "devops_cli_roadmap_shell_calls_total",
    InstrumentKind.COUNTER,
    "1",
    "Finished shell calls of roadmap agents that run tools, by row, toolset, command_class and "
    "error_class. The command_class is the first simple command of the list that is not cd, or the "
    "command after uv run, when it is in a fixed list (pytest, git, make, uv and others), else "
    "other. A command that holds only cd has the class cd. No argument or output text is a label. "
    "The error_class is none, exit_nonzero or timeout.",
)
ROADMAP_RESOLVE_ANSWERS_TOTAL = Instrument(
    "devops_cli_roadmap_resolve_answers_total",
    InstrumentKind.COUNTER,
    "1",
    "Questions that the answer step of devops roadmap resolve handled, by class and result. The "
    "class is the answer class K_TOOL, K_REC, K_DOC or K_BP of a kept answer, else the rule class "
    "of the question: ANSWERABLE, P_STEP, OWNER, FORM or WAIT. The result is answered, no_source, "
    "refused, refuted, framed, criterion, rule or unanswered. One count for each question of an "
    "item whose answers comment the step posts. At most 9 classes and 8 results",
)
ROADMAP_ROW_USEFUL_TOTAL = Instrument(
    "devops_cli_roadmap_row_useful_total",
    InstrumentKind.COUNTER,
    "1",
    "Items that a steward row acted on, counted once 7 days after the row acted, by row and "
    "useful. The row is resolve for an item with at least one kept answer, or split for a "
    "stalled item that the row split into parts. For resolve, useful is true when the status of "
    "the item changed or the item closed within the 7 days. For split, useful is true when a part "
    "got a status label other than status/new or closed within the 7 days. Else useful is false. "
    "The useful share of a row is its true count over its sum. At most 4 series: 2 rows and 2 "
    "values of useful",
)
ROADMAP_TOOL_ANSWER_CHARS = Instrument(
    "devops_cli_roadmap_tool_answer_chars",
    InstrumentKind.HISTOGRAM,
    "{char}",
    "Characters in the answer of each tool call of the roadmap agents that run tools, after the "
    "cut of the tool, by tool, row and toolset. The text of a refusal counts. A call that got no answer "
    "adds no observation",
)
ROADMAP_TOOL_CALLS_PER_RUN = Instrument(
    "devops_cli_roadmap_tool_calls_per_run",
    InstrumentKind.HISTOGRAM,
    "{call}",
    "Tool calls of each run of the roadmap agents that run tools, by row and toolset. A run that "
    "raised "
    "because a model call failed adds no observation",
)
ROADMAP_TOOL_LIMIT_HITS_TOTAL = Instrument(
    "devops_cli_roadmap_tool_limit_hits_total",
    InstrumentKind.COUNTER,
    "1",
    "Runs of the roadmap agents that run tools whose tools ended on a limit, by row, toolset and "
    "limit. "
    "The limit calls means fewer tool calls were left than a turn needs. The limit requests "
    "means one model request was left. The limit window means the messages filled the context "
    "window. One count for each run",
)
ROADMAP_TOOL_CUTS_TOTAL = Instrument(
    "devops_cli_roadmap_tool_cuts_total",
    InstrumentKind.COUNTER,
    "1",
    "Tool answers that a cap of a roadmap agent that runs tools cut, one count for each answer "
    "that lost text, by tool, row, toolset and cap: lines for CONST_ROADMAP_REFINE_TOOL_MAX_LINES, "
    "chars for CONST_ROADMAP_REFINE_TOOL_MAX_CHARS, spec for "
    "CONST_ROADMAP_STAGE_SPEC_MAX_CHARS, log for CONST_ROADMAP_STAGE_LOG_MAX_COUNT, map for "
    "CONST_ROADMAP_STAGE_MAP_MAX_FILES, and output_limits for the ToolOutputLimits of a Coder "
    "run. An answer that no cap cut adds nothing",
)
ROADMAP_AGE_LABELS = ("repo", "phase")
"""The labels of `ROADMAP_ITEM_AGE` and `ROADMAP_OLDEST_ITEM`, in the order the dashboard names them."""
ROADMAP_ITEM_AGE = Instrument(
    "devops_cli_roadmap_item_age_seconds",
    InstrumentKind.GAUGE,
    "s",
    "Age of the oldest open roadmap item in each phase, by repo and phase. The age is the time "
    "since the event that set the phase. Zero when no item is in the phase",
)
ROADMAP_OLDEST_ITEM = Instrument(
    "devops_cli_roadmap_oldest_item_number",
    InstrumentKind.GAUGE,
    "1",
    "Issue number of the oldest open roadmap item in each pair of repo and phase. The pair is "
    "the one that devops_cli_roadmap_item_age_seconds reports. Zero when no item is in the "
    "phase",
)
ROADMAP_ITEMS = Instrument(
    "devops_cli_roadmap_items",
    InstrumentKind.GAUGE,
    "1",
    "Open roadmap items counted by repo and phase, from the listing snapshot. A label set that "
    "goes away gets 0 once",
)
ROADMAP_STALLED_ITEMS = Instrument(
    "devops_cli_roadmap_stalled_items",
    InstrumentKind.GAUGE,
    "1",
    "Stalled open roadmap items counted by repo and phase. An item is stalled when its phase "
    "age is over the stall limit, no unit runs, it has no person cause and no claim. A tracker "
    "is never stalled. A Ready or Planned item that neither the stage row nor the implement row "
    "selects is parked and is not stalled. The implement row selects only an item of the effort "
    "set of the settings, so a Planned item of another effort or of no effort is parked. An item "
    "that waits behind the stage limit, the Planned limit or the implement limit is not stalled. "
    "An item with an open dependency is not stalled. An item that waits for a recorded date is not "
    "stalled before that date",
)
ROADMAP_PARKED_ITEMS = Instrument(
    "devops_cli_roadmap_parked_items",
    InstrumentKind.GAUGE,
    "1",
    "Parked open roadmap items counted by repo and phase. A parked item is one that neither the "
    "stage row nor the implement row takes: it is Ready or Planned, and the stage filter and the "
    "implement filter of the settings select it for neither row. The implement filter holds the "
    "effort set of the settings, so a Planned item of another effort or of no effort is parked. "
    "No row can move it, so it is not stalled. A label set that goes away gets 0 once",
)
ROADMAP_AGING_ITEMS = Instrument(
    "devops_cli_roadmap_aging_items",
    InstrumentKind.GAUGE,
    "1",
    "Open roadmap items whose age from creation is above the 7-day completed-issue lead time p85, "
    "counted by repo and phase. Omitted when the last 7 days hold no completed issue",
)
ROADMAP_ISSUE_BRANCHES = Instrument(
    "devops_cli_roadmap_issue_branches",
    InstrumentKind.GAUGE,
    "1",
    "Branches of origin that name one issue, by repo and issue: the cleanup row counts each "
    "branch of the form type/number-slug. A count above 1 means two branches hold the issue. "
    "A series that goes away gets 0 once",
)
ROADMAP_CLAIM_AGE = Instrument(
    "devops_cli_roadmap_claim_age_seconds",
    InstrumentKind.GAUGE,
    "s",
    "Age of the oldest claim on an open roadmap item, by repo. The age is the time since the "
    "owner label was set. Zero when no open item holds a claim",
)
ROADMAP_CLAIMS = Instrument(
    "devops_cli_roadmap_claims",
    InstrumentKind.GAUGE,
    "1",
    "Open roadmap items counted by repo and claimant kind (`service`, `agent` or `human`). Each "
    "round sends 0 for a kind that holds no open item, so the count stays current",
)
ROADMAP_INBOX_ITEMS = Instrument(
    "devops_cli_roadmap_inbox_items",
    InstrumentKind.GAUGE,
    "1",
    "Lines of the inbox of a repository that wait for a person, by repo and kind: blocked, "
    "refine, split, alternatives, failed, stage_retry, claim and labels. The kind queue is not "
    "counted, and an item adds one line for each kind that it matches. The metrics row of the "
    "Service and the inbox command send the count of each kind. One repository adds at most 8 "
    "series, so seven repositories add at most 56 series",
)
ROADMAP_PERSON_CAUSE_INFLOW_TOTAL = Instrument(
    "devops_cli_roadmap_person_cause_inflow_total",
    InstrumentKind.COUNTER,
    "1",
    "Items that a typed person cause added to the roadmap, one count for each item, by repo and "
    "cause: premise_reject, owner_question, supervise_cap, watch_cycles, refine_wait or "
    "intake_duplicate. One repository adds at most 6 series",
)
ROADMAP_PERSON_CAUSE_OUTFLOW_TOTAL = Instrument(
    "devops_cli_roadmap_person_cause_outflow_total",
    InstrumentKind.COUNTER,
    "1",
    "Items that a typed person cause closed or released, one count for each item, by repo and "
    "cause: premise_reject, owner_question, supervise_cap, watch_cycles, refine_wait or "
    "intake_duplicate. One repository adds at most 6 series",
)
ROADMAP_PERSON_CAUSE_AGE = Instrument(
    "devops_cli_roadmap_person_cause_age_seconds",
    InstrumentKind.GAUGE,
    "s",
    "Age of the oldest open roadmap item that a typed person cause holds, by repo and cause: "
    "premise_reject, owner_question, supervise_cap, watch_cycles, refine_wait or "
    "intake_duplicate. Zero when no open item is in the pair. One repository adds at most 6 series",
)
ROADMAP_ROW_SECONDS = Instrument(
    "devops_cli_roadmap_row_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Seconds that a roadmap row took to run, one sample for each run, by repo, row and result: "
    "success, error, stopped or held. A row that is not due, that the failure ledger "
    "suspends, or that a clone failure keeps from running adds no sample. One "
    "repository adds at most one series for each pair of a row and a result",
)
ROADMAP_P0_INFLOW_TOTAL = Instrument(
    "devops_cli_roadmap_p0_inflow_total",
    InstrumentKind.COUNTER,
    "1",
    "P0 roadmap items raised or placed by source (`intake`, `inherit`, `incident` or `person`) (#5510).",
)
ROADMAP_RETITLE_FAULTS_TOTAL = Instrument(
    "devops_cli_roadmap_retitle_faults_total",
    InstrumentKind.COUNTER,
    "1",
    "Retitle rule faults found by the sweep step, by repo and rule (#5507).",
)
ROADMAP_RETITLE_FIXES_TOTAL = Instrument(
    "devops_cli_roadmap_retitle_fixes_total",
    InstrumentKind.COUNTER,
    "1",
    "Title-rule faults fixed by intake, by repo (#5507).",
)
ROADMAP_RETITLE_FIX_LAG_SECONDS = Instrument(
    "devops_cli_roadmap_retitle_fix_lag_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Lag in seconds from issue edit to title fix by intake, by repo (#5507).",
)
ROADMAP_RETITLE_ERRORS_TOTAL = Instrument(
    "devops_cli_roadmap_retitle_errors_total",
    InstrumentKind.COUNTER,
    "1",
    "Unexpected bug errors in the retitle sweep step (target 0), by repo (#5507).",
)
ROADMAP_ROW_QUEUE_ITEMS = Instrument(
    "devops_cli_roadmap_row_queue_items",
    InstrumentKind.GAUGE,
    "1",
    "Items in the queue of a roadmap row, by repo and row, as the last successful round of the row "
    "counted them from the listing that it read (#5470, #9204). The rows intake, stage, implement, "
    "open, refine and alternatives send it. A round that fails or reads no listing sends nothing. "
    "One repository adds at most 6 series",
)
ROADMAP_ROW_INTERVAL_SECONDS = Instrument(
    "devops_cli_roadmap_row_interval_seconds",
    InstrumentKind.GAUGE,
    "s",
    "Seconds from the start of a round of a roadmap row to the start of its next round, by repo "
    "and row: the backlog interval while the queue holds the backlog threshold or more items, else "
    "the interval of the settings of the row (#5470, #9204). An unchecked item that comes after a "
    "round of alternatives makes its next round earlier than this value (#11697). It is sent with "
    "devops_cli_roadmap_row_queue_items. One repository adds at most 6 series",
)
ROADMAP_SWEEP_LAST_SUCCESS_TIMESTAMP = Instrument(
    "devops_cli_roadmap_sweep_last_success_timestamp_seconds",
    InstrumentKind.GAUGE,
    "s",
    "Unix timestamp of the last complete reconcile sweep of a repository (#4574), by repo. The "
    "sweep pod sends it when the pass of the repository ends (#11120). A sweep that finds the lock "
    "of the repository held, or that has a failed row, sends nothing",
)
ROADMAP_RUN_LAST_PAUSED_TIMESTAMP = Instrument(
    "devops_cli_roadmap_run_last_paused_timestamp_seconds",
    InstrumentKind.GAUGE,
    "s",
    "Unix timestamp of the last scheduled roadmap run that the maintenance pause stopped (#11120). "
    "It has no label of its own: the job label names the workload",
)
WEBHOOK_UNRESOLVED_DELIVERIES = Instrument(
    "devops_cli_service_webhook_unresolved_deliveries",
    InstrumentKind.GAUGE,
    "1",
    "Failed App webhook deliveries, one for each guid, that got no later 2xx answer (#4560). The "
    "row redeliver sends the count from the sweep pod (#11120)",
)
ROADMAP_STEP_SECONDS = Instrument(
    "devops_cli_roadmap_step_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Seconds that one step of a roadmap job or round took, one sample for each call of the "
    "step, by repo, row, step and result: ok or error. The labels are those of "
    "devops_cli_roadmap_row_seconds with a step. The stage row sends select and apply. The "
    "implement row sends publish with the same labels (#4067): the push of the branch and the "
    "draft. A stop pushes nothing and adds no sample. The intake row sends read, parse, embed, "
    "neighbour, model and write (#7595). A round sends changes, newest_issue, comment_stamps and "
    "listing under row round, or the active row name for listing inside a row (#9199). One "
    "repository adds at most 4 series for the stage row (2 steps and 2 results), 2 series for the "
    "implement row (1 step and 2 results), "
    "12 series for the intake row (6 steps and 2 results), 8 series for the row round (4 steps and "
    "2 results) and 38 series for listing in the 19 rows: up to 64 series. The histogram buckets "
    "add none",
)
ROADMAP_INTAKE_CANDIDATES_TOTAL = Instrument(
    "devops_cli_roadmap_intake_candidates_total",
    InstrumentKind.COUNTER,
    "1",
    "Candidates that an intake round decided, one count for each candidate, by repo and result: "
    "placed, duplicate, skipped or failed. A candidate that is placed and that the model flags as "
    "a possible duplicate counts as duplicate and not as placed: intake still places it. A "
    "candidate whose item a person changed since the plan counts as skipped, and the next plan "
    "decides it again. A candidate whose write failed counts as failed. A rate limit or an "
    "authentication error ends the round, and the candidates after it count nothing. The round "
    "sends 0 for the four results before its first candidate. One repository adds 4 series",
)
EMBEDDING_CACHE_LOOKUPS_TOTAL = Instrument(
    "devops_cli_embedding_cache_lookups_total",
    InstrumentKind.COUNTER,
    "1",
    "Embedding cache lookups, one for each text that an embedding request gets, by result: hit "
    "or miss. A hit names its tier: memory for the cache of the process, valkey, or disk for "
    "the cache file that keeps the vectors of intake between runs",
)
BRAIN_CACHE_TOTAL = Instrument(
    "devops_cli_brain_cache_total",
    InstrumentKind.COUNTER,
    "1",
    "Reads of the cached issue in the project brain (#6013), by row and result: hit when the brain "
    "answered, or miss when GitHub was read",
)
BRAIN_READS_TOTAL = Instrument(
    "devops_cli_brain_reads_total",
    InstrumentKind.COUNTER,
    "1",
    "Reads of the project brain (#4668), by store (snapshot, fact, issue, traffic for the traffic "
    "reads that the pods of the metrics row share, #11664, or brain_index for the index of the "
    "alternatives results, #4676) and result: memory, "
    "local or shared for the tier that gave the value (local is the snapshot file of the "
    "process), source when no tier held it, fallback when the shared tier failed or its breaker "
    "was open, or when a brain-sync did not complete because the store of the index did not "
    "answer or is not configured, private for a repository that the shared tier does not hold, "
    "and unknown for a "
    "repository whose visibility is not known (its read failed, or a webhook delivery carried "
    "none and the process held none), whose shared copy is not used",
)
BRAIN_WRITES_TOTAL = Instrument(
    "devops_cli_brain_writes_total",
    InstrumentKind.COUNTER,
    "1",
    "Writes of the project brain to the shared tier (#4668), by store and result: shared, "
    "unchanged when the shared snapshot already holds the same records, skipped while the tier "
    "failed, oversize for a value over 1 MiB or a snapshot over 128 MiB of record JSON, which "
    "stays local, older when the shared "
    "snapshot is newer or another writer won, or when the brain index holds the entry of a "
    "newer check (#4676), private, removed for the shared snapshot of a "
    "repository that became private or of a repository whose visibility read failed and whose "
    "last save is older than 30 minutes, and unknown for a repository whose visibility is not "
    "known (its read failed, or a webhook delivery carried none and the process held none), "
    "which writes nothing",
)
BRAIN_REFERENCES_TOTAL = Instrument(
    "devops_cli_brain_references_total",
    InstrumentKind.COUNTER,
    "1",
    "Searches and links of the reference step of the alternatives check (#4672), by provider "
    "and result. The providers are github-code, github-repository, mcp-code for the optional MCP "
    "server, web for a documentation link among the sources of the check, and step for what the "
    "step counts for itself. A search adds 1 with hit, empty or failed, and a documentation page "
    "that cannot be read adds 1 with failed. A verified link adds 1 with verified in mode plan, "
    "or with linked when mode on writes it. An optional provider that is down at the start of a "
    "run adds 1 with unavailable. Under the provider step, a query that the guard of the web "
    "search refuses adds 1 with refused, a step that passes its time bound adds 1 with timeout, "
    "and a step whose work ends with an error adds 1 with failed. At most 20 series",
)
VALKEY_CACHE_ERRORS_TOTAL = Instrument(
    "devops_cli_valkey_cache_errors_total",
    InstrumentKind.COUNTER,
    "1",
    "Commands of the Valkey cache tier that failed or that its open breaker did not send "
    "(#4668), by command (op) and error: timeout, connection, auth, reply, open, or budget for a "
    "load of a shared snapshot that passed its time budget",
)
BRAIN_GITHUB_REQUESTS_SAVED_TOTAL = Instrument(
    "devops_cli_brain_github_requests_saved_total",
    InstrumentKind.COUNTER,
    "1",
    "Listing pages of a full read that a process did not send because it took the shared "
    "snapshot (#4668), by store",
)
BRAIN_ENTRIES = Instrument(
    "devops_cli_brain_entries",
    InstrumentKind.GAUGE,
    "1",
    "Item entries that the brain index of a repository held when the last brain-sync of the "
    "alternatives row ended (#4676), by store (brain_index) and repo",
)
BRAIN_SYNC_LAG = Instrument(
    "devops_cli_brain_sync_lag_seconds",
    InstrumentKind.GAUGE,
    "s",
    "Time from the end of a brain-sync of a repository to the next one, which copies the "
    "alternatives results into the brain index (#4676), by store (brain_index) and repo. The "
    "bound is the interval of the alternatives row and the time of one round; a sync that does "
    "not complete records no value",
)
BRAIN_FIRST_READS_TOTAL = Instrument(
    "devops_cli_brain_first_reads_total",
    InstrumentKind.COUNTER,
    "1",
    "First brain reads of alternatives checks (#7388) and items whose first entry brain-sync "
    "wrote (#4676), by row and result (answered, partial or none for a check read; no result "
    "label for a sync count)",
)
BRAIN_TASK_RUNS_TOTAL = Instrument(
    "devops_cli_brain_task_runs_total",
    InstrumentKind.COUNTER,
    "1",
    "Completed runs of project brain upkeep tasks (#4687), by task and result",
)
BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS = Instrument(
    "devops_cli_brain_task_last_success_timestamp_seconds",
    InstrumentKind.GAUGE,
    "s",
    "Unix timestamp of the last successful run of each project brain upkeep task (#4687), by "
    "task. Before the first successful run of the task, the gauge holds the process start time "
    "(#9153)",
)
BRAIN_ENTRIES_CHANGED_TOTAL = Instrument(
    "devops_cli_brain_entries_changed_total",
    InstrumentKind.COUNTER,
    "1",
    "Brain entries changed by upkeep tasks (#4687), by task and kind",
)
BRAIN_KEYS_REMOVED_TOTAL = Instrument(
    "devops_cli_brain_keys_removed_total",
    InstrumentKind.COUNTER,
    "1",
    "Stale or orphan brain keys removed by repair (#4687), by reason",
)
BRAIN_PROPOSALS_TOTAL = Instrument(
    "devops_cli_brain_proposals_total",
    InstrumentKind.COUNTER,
    "1",
    "Decisions of pending project brain proposals (#9640), by outcome: accepted, "
    "refused_no_source, refused_gate (propose would refuse the waiting record or knows its text, "
    "#11905), refused_cap or refused_verdict (a verdict that does not fit its entry, #11728) in "
    "mode on, and planned_accept, "
    "planned_refuse or planned_refused_cap in mode plan. A brain command sends a zero sample of "
    "each of these outcomes when it starts, so the rule BrainCapRefusals reads a series before the "
    "first refusal at the cap (#10779). The publish phase of a stage or implement run counts "
    "unsent for each proposal that the store did not take in time (#9695)",
)
BRAIN_JOB_EXPOSED_TOTAL = Instrument(
    "devops_cli_brain_job_exposed_total",
    InstrumentKind.COUNTER,
    "1",
    "Brain entries that the digest of a stage or implement run gave to its agent (#9695), by row",
)
BRAIN_JOB_WRONG_FLAGS_TOTAL = Instrument(
    "devops_cli_brain_job_wrong_flags_total",
    InstrumentKind.COUNTER,
    "1",
    "Entries of its digest that the agent of a stage or implement run flagged as wrong (#9695), "
    "by row",
)
BRAIN_HASH_BYTES = Instrument(
    "devops_cli_brain_hash_bytes",
    InstrumentKind.GAUGE,
    "By",
    "Bytes of the brain hashes of valkey-roadmap (#9693), by kind (entries, pending_ws, "
    "pending_job, pending_curator, deny, jobdigest), from MEMORY USAGE. The state loop of the "
    "brain endpoint sets it every 60 s",
)
BRAIN_HASH_TOTAL_BYTES = Instrument(
    "devops_cli_brain_hash_total_bytes",
    InstrumentKind.GAUGE,
    "By",
    "Bytes of all brain hashes of valkey-roadmap (#9693), the sum of the kinds. The cap of all "
    "brain hashes is 16 MiB. The state loop of the brain endpoint sets it every 60 s",
)
BRAIN_PENDING = Instrument(
    "devops_cli_brain_pending",
    InstrumentKind.GAUGE,
    "1",
    "Pending proposals of the project brain (#9693), by origin (workstation, job, curator), "
    "without a damaged record, which gets no decision (#11885). "
    "The state loop of the brain endpoint sets it every 60 s",
)
BRAIN_PROPOSAL_OLDEST_AGE_SECONDS = Instrument(
    "devops_cli_brain_proposal_oldest_age_seconds",
    InstrumentKind.GAUGE,
    "s",
    "Age of the oldest pending proposal of the project brain (#9693), by origin, without a "
    "damaged record (#11885). It is 0 when no proposal waits",
)
BRAIN_CONFLICTS_OPEN = Instrument(
    "devops_cli_brain_conflicts_open",
    InstrumentKind.GAUGE,
    "1",
    "Active brain entries that have at least one active entry of the same scope in conflict_with "
    "(#9693, #11957), by kind. A series is 0 when no active pair remains, and a restore of an "
    "ended entry opens the pair again",
)
BRAIN_REVIEW_QUEUE_DEPTH = Instrument(
    "devops_cli_brain_review_queue_depth",
    InstrumentKind.GAUGE,
    "1",
    "Brain entries that wait for review (#9693), by class: approval (review_state is "
    "pending_review) and due (an active entry that is no decision and has a past review_by)",
)
BRAIN_REVIEW_TOTAL = Instrument(
    "devops_cli_brain_review_total",
    InstrumentKind.COUNTER,
    "1",
    "Cases that the daily review of the project brain judged (#11723, #11742, #11863), by class "
    "and verdict: add or refuse for a topic of jobs, approve, publish or refuse for an approval, "
    "stale for a conflict, confirm or stale for a due or flagged entry, distinct, conflict or "
    "supersede for a pair, and none for a case with no valid reply. Mode plan counts a verdict "
    "that it does not apply",
)
BRAIN_TASK_MODE = Instrument(
    "devops_cli_brain_task_mode",
    InstrumentKind.GAUGE,
    "1",
    "Mode of the last run of each project brain upkeep task (#9693), by task and mode. The "
    "gauge is 1 for the mode of the last run",
)
BRAIN_MCP_REQUESTS_TOTAL = Instrument(
    "devops_cli_brain_mcp_requests_total",
    InstrumentKind.COUNTER,
    "1",
    "Tool calls of the brain endpoint (#9693), by tool and outcome: ok, degraded (a tier of the "
    "search failed), missing (the brain holds no such entry), refused (a wrong contract or a wrong "
    "argument of the client), unavailable (no tier answered) or error (any other failure, a store "
    "that does not answer, a timeout, and an answer that is no JSON object)",
)
BRAIN_MCP_REQUEST_DURATION_SECONDS = Instrument(
    "devops_cli_brain_mcp_request_duration_seconds",
    InstrumentKind.HISTOGRAM,
    "s",
    "Duration of a tool call of the brain endpoint (#9693), by tool",
)
BRAIN_CLIENT_CALLS_TOTAL = Instrument(
    "devops_cli_brain_client_calls_total",
    InstrumentKind.COUNTER,
    "1",
    "Calls of a workstation to the brain endpoint (#9694), by outcome: ok, refused (the token, a "
    "redirect or the egress check), store_unavailable (the endpoint answers and its store does "
    "not), unavailable or error. A call that the open breaker does not send is not counted",
)
BRAIN_MEMORY_PUSH_TOTAL = Instrument(
    "devops_cli_brain_memory_push_total",
    InstrumentKind.COUNTER,
    "1",
    "Memory notes that a push of a workstation read (#9696), by harness and outcome: created, "
    "updated, deleted (the note is gone, or it must not stay in the brain), known, quarantined (a "
    "rule holds it back) or waiting (the push stopped before it)",
)
EMBEDDING_CACHE_SIZE = Instrument(
    "devops_cli_embedding_cache_size",
    InstrumentKind.GAUGE,
    "1",
    "Embeddings that the memory cache of the process held after its last embedding request",
)
RAG_EMBEDDING_BATCH_SIZE = Instrument(
    "devops_cli_rag_embedding_batch_size",
    InstrumentKind.GAUGE,
    "1",
    "Texts in each embedding request after the last change of the adaptive batch size",
)
RAG_EMBEDDING_BATCH_RESIZES_TOTAL = Instrument(
    "devops_cli_rag_embedding_batch_resizes_total",
    InstrumentKind.COUNTER,
    "1",
    "Changes of the adaptive embedding batch size, by action: additive_increase after enough "
    "fast batches, or multiplicative_decrease after a slow or failed batch",
)
RAG_DRIFT_SCORE = Instrument(
    "devops_cli_rag_drift_score",
    InstrumentKind.GAUGE,
    "1",
    "Share of a project's files that changed, were added or were deleted since its last index, "
    "from its last drift check, by project",
)
RAG_DRIFT_DETECTED = Instrument(
    "devops_cli_rag_drift_detected",
    InstrumentKind.GAUGE,
    "1",
    "Whether the last drift check of a project found drift in its files or its git head: 1, or 0, "
    "by project",
)
RAG_INVESTIGATIONS_TOTAL = Instrument(
    "devops_cli_rag_investigations_total",
    InstrumentKind.COUNTER,
    "1",
    "RAG context retrievals that finished, by outcome: found when they returned context, or empty",
)
RAG_STOPS_TOTAL = Instrument(
    "devops_cli_rag_stops_total",
    InstrumentKind.COUNTER,
    "1",
    "Processes that turned RAG off for the rest of their run after an embedding failure",
)
RAG_INGEST_RUNS_TOTAL = Instrument(
    "devops_cli_rag_ingest_runs_total",
    InstrumentKind.COUNTER,
    "1",
    "RAG repository ingestion runs, by repo and result: success, error, or deadline for a run "
    "that stopped before the deadline of its pod",
)
RAG_INGEST_LAST_SUCCESS_TIMESTAMP = Instrument(
    "devops_cli_rag_ingest_last_success_timestamp_seconds",
    InstrumentKind.GAUGE,
    "s",
    "Timestamp of the last successful RAG repository ingestion run, by repo",
)
VULNERABILITY_LOOKUPS_TOTAL = Instrument(
    "devops_cli_vulnerability_lookups_total",
    InstrumentKind.COUNTER,
    "1",
    "Packages looked up in a vulnerability database, by source, status and batch: true when one "
    "batch request looked them up",
)
THREAT_INTEL_LOOKUPS_TOTAL = Instrument(
    "devops_cli_threat_intel_lookups_total",
    InstrumentKind.COUNTER,
    "1",
    "Domains that a threat-intelligence source was asked about, by source and status: ok, "
    "unavailable or failed. A domain that the cache answered is not counted",
)

PROJECT_COMMITS = Instrument(
    "devops_cli_project_commits",
    InstrumentKind.GAUGE,
    "1",
    "Project commits count by repo and release",
)
PROJECT_PRS = Instrument(
    "devops_cli_project_prs",
    InstrumentKind.GAUGE,
    "1",
    "Project pull requests merged by repo and release",
)
PROJECT_ITEMS = Instrument(
    "devops_cli_project_items",
    InstrumentKind.GAUGE,
    "1",
    "Roadmap items, the issues with a priority label, by repo, release, state, type and "
    "priority. "
    "The repo is the casefolded owner/name of the repository. "
    "The release is the first v* tag whose commits close the item. "
    "A label is empty when the item has no value for it",
)
PROJECT_ITEM_LABELS = ("release", "state", "type", "priority")
"""The labels of `PROJECT_ITEMS`, in the order the dashboard names them."""
PROJECT_TRAFFIC_VIEWS = Instrument(
    "devops_cli_project_traffic_views",
    InstrumentKind.GAUGE,
    "1",
    "GitHub repository total page views count, by repo",
)
PROJECT_TRAFFIC_VIEWS_UNIQUES = Instrument(
    "devops_cli_project_traffic_views_uniques",
    InstrumentKind.GAUGE,
    "1",
    "GitHub repository unique visitors count, by repo",
)
PROJECT_TRAFFIC_CLONES = Instrument(
    "devops_cli_project_traffic_clones",
    InstrumentKind.GAUGE,
    "1",
    "GitHub repository total git clones count, by repo",
)
PROJECT_TRAFFIC_CLONES_UNIQUES = Instrument(
    "devops_cli_project_traffic_clones_uniques",
    InstrumentKind.GAUGE,
    "1",
    "GitHub repository unique cloners count, by repo",
)
PROJECT_TRAFFIC_REFERRERS = Instrument(
    "devops_cli_project_traffic_referrers",
    InstrumentKind.GAUGE,
    "1",
    "GitHub repository traffic referrals count by repo and referrer source",
)
PROJECT_TRAFFIC_PATHS = Instrument(
    "devops_cli_project_traffic_paths",
    InstrumentKind.GAUGE,
    "1",
    "GitHub repository traffic page views by repo and content path",
)
PROJECT_STARS = Instrument(
    "devops_cli_project_stars",
    InstrumentKind.GAUGE,
    "1",
    "GitHub repository stargazers count, by repo",
)
UPSTREAM_SERVICE_STATUS = Instrument(
    "devops_cli_upstream_service_status",
    InstrumentKind.GAUGE,
    "1",
    "Upstream cloud service operational status severity code (0=none/operational, 1=minor, 2=major, 3=critical) by service",
)
UPSTREAM_COMPONENT_STATUS = Instrument(
    "devops_cli_upstream_component_status",
    InstrumentKind.GAUGE,
    "1",
    "Upstream cloud service component status code (0=operational, 1=degraded, 2=partial_outage, 3=major_outage) by service and component",
)
RESEARCH_OPEN_FINDINGS = Instrument(
    "devops_cli_research_open_findings",
    InstrumentKind.GAUGE,
    "1",
    "Open research findings, by severity: the advisories that affect a pin of the project. `devops research sweep` sets one value for each severity of the scale, with zero for a severity that has no finding. It sets none when a lookup got no answer",
)

REPOS_DRIFT_ROWS = Instrument(
    "devops_cli_repos_drift_rows",
    InstrumentKind.GAUGE,
    "1",
    "Rows of the last drift check of a repository of service.repos, by repo and state: drift "
    "(pending, failed or waiting) or not_readable. `devops repos onboard --all --plan` sets both "
    "values of each repository, zero included, and counts no row that informs only",
)

TF_DRIFT_CHANGES = Instrument(
    "devops_cli_tf_drift_changes",
    InstrumentKind.GAUGE,
    "1",
    "Changes that the last drift check of an OpenTofu root counts, by repo and stack (the path of "
    "the root in its repository): the drifted resources and the changed outputs. `devops tf drift` "
    "sets it for a root that `tf.stacks` names, zero included, and sets nothing when the check fails",
)

INFRA_DRIFT_HOSTS = Instrument(
    "devops_cli_infra_drift_hosts",
    InstrumentKind.GAUGE,
    "1",
    "Hosts of an infra repo with drift in the last drift check, by repo",
)

INFRA_RUNS_TOTAL = Instrument(
    "devops_cli_infra_runs_total",
    InstrumentKind.COUNTER,
    "1",
    "Runs of devops infra that can change or check the hosts of an infra repo, by repo, command (apply, drift, node drain, node uncordon, node restart or node reboot) and result: ok, drift, refused, stopped or failed",
)
STORE_PENDING_UPLOADS = Instrument(
    "devops_cli_store_pending_uploads",
    InstrumentKind.GAUGE,
    "1",
    "Number of uploads queued locally in store/pending.jsonl awaiting sync",
)
DEPENDENCIES_OUTDATED = Instrument(
    "devops_cli_dependencies_outdated",
    InstrumentKind.GAUGE,
    "1",
    "Outdated dependencies reported by Renovate, by repository and manager; at most 140 series across 7 repositories and 20 managers.",
)
DEPENDENCIES_TRACKED = Instrument(
    "devops_cli_dependencies_tracked",
    InstrumentKind.GAUGE,
    "1",
    "Tracked dependencies reported by Renovate, by repository and manager; at most 140 series across 7 repositories and 20 managers.",
)
DEPENDENCIES_LIBYEARS = Instrument(
    "devops_cli_dependencies_libyears",
    InstrumentKind.GAUGE,
    "1",
    "Total dependency lag in libyears reported by Renovate, by repository and manager; at most 140 series across 7 repositories and 20 managers.",
)
DEPENDENCY_UPDATE_OLDEST_PENDING_SECONDS = Instrument(
    "devops_cli_dependency_update_oldest_pending_seconds",
    InstrumentKind.GAUGE,
    "s",
    "Age in seconds of the oldest pending dependency update per repository from Renovate, or 0 when none are pending; at most 7 series across 7 repositories.",
)

SERVICE_JOBS_TOTAL = Instrument(
    CONST_SERVICE_METRIC_JOBS,
    InstrumentKind.COUNTER,
    "1",
    "Roadmap rows that ended, counted by the row pod under its own job label, by repo, row, "
    "result, severity and class",
)
SERVICE_STAGE_JOBS_TOTAL = Instrument(
    CONST_SERVICE_METRIC_STAGE_JOBS,
    InstrumentKind.COUNTER,
    "1",
    "Stage Jobs that the row stage counted, by repo, result and class",
)
SERVICE_FIX_CHECKS_JOBS_TOTAL = Instrument(
    CONST_SERVICE_METRIC_FIX_CHECKS_JOBS,
    InstrumentKind.COUNTER,
    "1",
    "Fix-checks Jobs that the row watch counted, by repo and result",
)
SERVICE_IMPLEMENT_JOBS_TOTAL = Instrument(
    CONST_SERVICE_METRIC_IMPLEMENT_JOBS,
    InstrumentKind.COUNTER,
    "1",
    "Implement Jobs that the row implement counted, by repo, item_class, size_bucket and result",
)
SERVICE_IMPLEMENT_FAILURES_TOTAL = Instrument(
    CONST_SERVICE_METRIC_IMPLEMENT_FAILURES,
    InstrumentKind.COUNTER,
    "1",
    "Implement Jobs that ended in a failure, by repo and class",
)
SERVICE_IMPLEMENT_REPAIR_ROUNDS_TOTAL = Instrument(
    CONST_SERVICE_METRIC_IMPLEMENT_REPAIR_ROUNDS,
    InstrumentKind.COUNTER,
    "1",
    "Repair rounds of the implement Jobs, by repo and item_class",
)
SERVICE_IMPLEMENT_TOKENS_TOTAL = Instrument(
    CONST_SERVICE_METRIC_IMPLEMENT_TOKENS,
    InstrumentKind.COUNTER,
    "1",
    "Tokens that the implement Jobs spent, by repo and item_class",
)
SERVICE_JOB_SUSPENDED = Instrument(
    CONST_SERVICE_METRIC_JOB_SUSPENDED,
    InstrumentKind.GAUGE,
    "1",
    "Whether a row waits for its next probe round after it failed its limit of rounds, by repo, "
    "row and class",
)
SERVICE_JOB_RETRY_AFTER_SECONDS = Instrument(
    CONST_SERVICE_METRIC_JOB_RETRY_AFTER_SECONDS,
    InstrumentKind.GAUGE,
    "1",
    "Seconds before the next probe round of a row that waits, by repo, row and class",
)
SERVICE_IMPLEMENT_CONSECUTIVE_FAILURES = Instrument(
    CONST_SERVICE_METRIC_IMPLEMENT_CONSECUTIVE_FAILURES,
    InstrumentKind.GAUGE,
    "1",
    "Implement Jobs of a repository that failed in a row with one class, by repo and class",
)
SERVICE_IMPLEMENT_HOLD_START_TIMESTAMP = Instrument(
    CONST_SERVICE_METRIC_IMPLEMENT_HOLD_START,
    InstrumentKind.GAUGE,
    "s",
    "Unix timestamp of the start of the hold of the implement lane of a repository (#11389), by "
    "repo and class. A round sends it only while the lane is held",
)
SERVICE_WEBHOOK_DELIVERY_FAILURES = Instrument(
    CONST_SERVICE_METRIC_WEBHOOK_DELIVERY_FAILURES,
    InstrumentKind.GAUGE,
    "1",
    "Unresolved failed App webhook deliveries in the window, by repo and code",
)

INSTRUMENTS: tuple[Instrument, ...] = (
    COMMAND_TOTAL,
    COMMAND_DURATION,
    USAGE_ERROR_TOTAL,
    HELP_REQUESTS_TOTAL,
    SUBCOMMAND_DURATION,
    SUBPROCESS_DURATION,
    TELEMETRY_TESTS_TOTAL,
    REVIEW_DURATION,
    FINDINGS_TOTAL,
    DOCS_FINDINGS_TOTAL,
    AI_REQUESTS_TOTAL,
    AI_TOKENS_TOTAL,
    AI_SPEND_USD_TOTAL,
    AI_MODEL_ANSWERS_TOTAL,
    AI_JSON_REPAIRS_TOTAL,
    AI_GATEWAY_SLOT_WAIT,
    AI_OLLAMA_SLOT_WAIT,
    AI_MODEL_CALL_SLOT_WAIT,
    AI_MODEL_CALL_SLOT_WAITING,
    AI_CHAT_DURATION,
    AI_STRUCTURED_ATTEMPTS_TOTAL,
    AI_PREWARMS_TOTAL,
    AI_GATEWAY_PROBE_DURATION,
    AI_GATEWAY_HEALTHY,
    AI_GATEWAY_FAILOVERS_TOTAL,
    AI_CAPABILITY_GATE_TOTAL,
    AI_LENS_TOTAL,
    RAG_QUERY_DURATION,
    RAG_RERANK_TOTAL,
    QDRANT_RETRIES_TOTAL,
    GITHUB_REQUESTS_TOTAL,
    GITHUB_THROTTLE_WAIT,
    GITHUB_GRAPHQL_POINTS_TOTAL,
    GITHUB_PACE_WAIT_SECONDS,
    GITHUB_LEDGER_LOCK_WAIT_SECONDS,
    GITHUB_SESSION_REQUEST_SECONDS,
    SERVICE_BUDGET_WAIT_SECONDS,
    GITHUB_RATE_LIMIT_LIMIT,
    GITHUB_RATE_LIMIT_REMAINING,
    GITHUB_RATE_LIMIT_USED,
    GITHUB_RATE_LIMIT_RESET,
    WEB_SEARCHES_TOTAL,
    PAGE_TEXT_FETCHES_TOTAL,
    ROADMAP_REFINE_COMMENTS_CAPPED_TOTAL,
    ROADMAP_COMMENT_REPEATS_REFUSED_TOTAL,
    ROADMAP_RECORD_REPAIRS_TOTAL,
    ROADMAP_RECORD_LOST_EDIT_TOTAL,
    ROADMAP_ALTERNATIVES_TOTAL,
    ROADMAP_ALTERNATIVES_UNCHECKED_ITEMS,
    ROADMAP_ALTERNATIVES_OLDEST_CHECK_AGE,
    ROADMAP_ALTERNATIVES_SEARCHES,
    ROADMAP_CONFLICTED_PULLS,
    ROADMAP_PAGE_FETCHES_TOTAL,
    PROJECT_REVIEW_NARRATIVE_TOTAL,
    DECISION_POINT_TOTAL,
    DECISION_POINT_DURATION,
    DECISION_POINT_FAILED_TOTAL,
    ROADMAP_STAGE_TOTAL,
    ROADMAP_TOOL_CALLS_TOTAL,
    ROADMAP_RESOLVE_ANSWERS_TOTAL,
    ROADMAP_ROW_USEFUL_TOTAL,
    ROADMAP_TOOL_ANSWER_CHARS,
    ROADMAP_TOOL_CALLS_PER_RUN,
    ROADMAP_TOOL_LIMIT_HITS_TOTAL,
    ROADMAP_TOOL_CUTS_TOTAL,
    ROADMAP_SHELL_CALLS_TOTAL,
    ROADMAP_ITEM_AGE,
    ROADMAP_OLDEST_ITEM,
    ROADMAP_ITEMS,
    ROADMAP_STALLED_ITEMS,
    ROADMAP_PARKED_ITEMS,
    ROADMAP_AGING_ITEMS,
    ROADMAP_ISSUE_BRANCHES,
    ROADMAP_CLAIM_AGE,
    ROADMAP_CLAIMS,
    ROADMAP_INBOX_ITEMS,
    ROADMAP_PERSON_CAUSE_INFLOW_TOTAL,
    ROADMAP_PERSON_CAUSE_OUTFLOW_TOTAL,
    ROADMAP_PERSON_CAUSE_AGE,
    ROADMAP_ROW_SECONDS,
    ROADMAP_P0_INFLOW_TOTAL,
    ROADMAP_RETITLE_FAULTS_TOTAL,
    ROADMAP_RETITLE_FIXES_TOTAL,
    ROADMAP_RETITLE_FIX_LAG_SECONDS,
    ROADMAP_RETITLE_ERRORS_TOTAL,
    ROADMAP_ROW_QUEUE_ITEMS,
    ROADMAP_ROW_INTERVAL_SECONDS,
    ROADMAP_SWEEP_LAST_SUCCESS_TIMESTAMP,
    ROADMAP_RUN_LAST_PAUSED_TIMESTAMP,
    WEBHOOK_UNRESOLVED_DELIVERIES,
    ROADMAP_STEP_SECONDS,
    ROADMAP_INTAKE_CANDIDATES_TOTAL,
    EMBEDDING_CACHE_LOOKUPS_TOTAL,
    BRAIN_CACHE_TOTAL,
    BRAIN_READS_TOTAL,
    BRAIN_REFERENCES_TOTAL,
    BRAIN_WRITES_TOTAL,
    VALKEY_CACHE_ERRORS_TOTAL,
    BRAIN_GITHUB_REQUESTS_SAVED_TOTAL,
    BRAIN_ENTRIES,
    BRAIN_SYNC_LAG,
    BRAIN_FIRST_READS_TOTAL,
    BRAIN_TASK_RUNS_TOTAL,
    BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS,
    BRAIN_ENTRIES_CHANGED_TOTAL,
    BRAIN_KEYS_REMOVED_TOTAL,
    BRAIN_JOB_EXPOSED_TOTAL,
    BRAIN_JOB_WRONG_FLAGS_TOTAL,
    BRAIN_PROPOSALS_TOTAL,
    BRAIN_HASH_BYTES,
    BRAIN_HASH_TOTAL_BYTES,
    BRAIN_PENDING,
    BRAIN_PROPOSAL_OLDEST_AGE_SECONDS,
    BRAIN_CONFLICTS_OPEN,
    BRAIN_REVIEW_QUEUE_DEPTH,
    BRAIN_REVIEW_TOTAL,
    BRAIN_TASK_MODE,
    BRAIN_MCP_REQUESTS_TOTAL,
    BRAIN_MCP_REQUEST_DURATION_SECONDS,
    BRAIN_CLIENT_CALLS_TOTAL,
    BRAIN_MEMORY_PUSH_TOTAL,
    EMBEDDING_CACHE_SIZE,
    RAG_EMBEDDING_BATCH_SIZE,
    RAG_EMBEDDING_BATCH_RESIZES_TOTAL,
    RAG_DRIFT_SCORE,
    RAG_DRIFT_DETECTED,
    RAG_INVESTIGATIONS_TOTAL,
    RAG_STOPS_TOTAL,
    RAG_INGEST_RUNS_TOTAL,
    RAG_INGEST_LAST_SUCCESS_TIMESTAMP,
    VULNERABILITY_LOOKUPS_TOTAL,
    THREAT_INTEL_LOOKUPS_TOTAL,
    PROJECT_COMMITS,
    PROJECT_PRS,
    PROJECT_ITEMS,
    PROJECT_TRAFFIC_VIEWS,
    PROJECT_TRAFFIC_VIEWS_UNIQUES,
    PROJECT_TRAFFIC_CLONES,
    PROJECT_TRAFFIC_CLONES_UNIQUES,
    PROJECT_TRAFFIC_REFERRERS,
    PROJECT_TRAFFIC_PATHS,
    PROJECT_STARS,
    UPSTREAM_SERVICE_STATUS,
    UPSTREAM_COMPONENT_STATUS,
    RESEARCH_OPEN_FINDINGS,
    REPOS_DRIFT_ROWS,
    TF_DRIFT_CHANGES,
    INFRA_DRIFT_HOSTS,
    INFRA_RUNS_TOTAL,
    STORE_PENDING_UPLOADS,
    DEPENDENCIES_OUTDATED,
    DEPENDENCIES_TRACKED,
    DEPENDENCIES_LIBYEARS,
    DEPENDENCY_UPDATE_OLDEST_PENDING_SECONDS,
    SERVICE_JOBS_TOTAL,
    SERVICE_STAGE_JOBS_TOTAL,
    SERVICE_FIX_CHECKS_JOBS_TOTAL,
    SERVICE_IMPLEMENT_JOBS_TOTAL,
    SERVICE_IMPLEMENT_FAILURES_TOTAL,
    SERVICE_IMPLEMENT_REPAIR_ROUNDS_TOTAL,
    SERVICE_IMPLEMENT_TOKENS_TOTAL,
    SERVICE_JOB_SUSPENDED,
    SERVICE_JOB_RETRY_AFTER_SECONDS,
    SERVICE_IMPLEMENT_CONSECUTIVE_FAILURES,
    SERVICE_IMPLEMENT_HOLD_START_TIMESTAMP,
    SERVICE_WEBHOOK_DELIVERY_FAILURES,
)


@functools.cache
def caller_label() -> str:
    """The caller of this process for the command metrics: `person`, `agent`, `service`, `ci` or `mcp`.

    `usage_caller()` reads only the environment, so the process reads it once and keeps the value
    (#9220). A test that changes the environment clears the cache.
    """
    from devops_cli.telemetry.usage_errors import usage_caller

    return usage_caller().value


def emit(instrument: Instrument, value: float, attributes: dict[str, Any] | None = None) -> None:
    """Add to a counter, record a gauge, or observe a histogram value."""
    from devops_cli.telemetry.tracer import get_tracer

    tracer = get_tracer()
    if instrument.kind is InstrumentKind.COUNTER:
        tracer.increment_counter(
            instrument.name, value, unit=instrument.unit, attributes=attributes
        )
    elif instrument.kind is InstrumentKind.GAUGE:
        tracer.record_gauge(instrument.name, value, unit=instrument.unit, attributes=attributes)
    else:
        tracer.record_histogram(
            instrument.name,
            value,
            unit=instrument.unit,
            attributes=attributes,
        )


def prime_counter(instrument: Instrument, label_sets: Iterable[Mapping[str, Any]]) -> None:
    """Emit a zero sample for each known attribute set and flush so ``increase()`` counts the
    first increment (#5210). Empty ``label_sets`` emits nothing."""
    if instrument.kind is not InstrumentKind.COUNTER:
        raise ValidationError(f"{instrument.name} is a {instrument.kind.value}, expected counter")
    sets = [dict(labels) for labels in label_sets]
    if not sets:
        return
    from devops_cli.telemetry.tracer import get_tracer

    tracer = get_tracer()
    for labels in sets:
        tracer.increment_counter(instrument.name, 0.0, unit=instrument.unit, attributes=labels)
    tracer.flush()


def emit_primed(instrument: Instrument, value: float, attributes: dict[str, Any]) -> None:
    """Send a zero sample of the label set, and then send `value` for that label set.

    A cluster pod starts a new series when it counts, and `increase()` loses the first count
    unless a sample of 0 comes first (#6425). A workstation sends `value` only.
    """
    from devops_cli.core.caller import runs_in_cluster

    if runs_in_cluster():
        prime_counter(instrument, [attributes])
    emit(instrument, value, attributes)


def bounded_label(value: str) -> str:
    """A label value that a caller set, cut to a safe length and set of characters.

    Each character outside `CONST_METRIC_LABEL_UNSAFE_RE`'s allowed set becomes `_`, and the
    text keeps at most `CONST_METRIC_LABEL_MAX_LENGTH` characters.
    """
    return CONST_METRIC_LABEL_UNSAFE_RE.sub("_", value)[:CONST_METRIC_LABEL_MAX_LENGTH]


def bounded_model_label(model: str, allowed: Container[str]) -> str:
    """A model label value: `bounded_label(model)` when model is in `allowed`, else `other`.

    A model that no server reports shows as `CONST_METRIC_LABEL_OTHER` (#2742).
    """
    if model in allowed:
        return bounded_label(model)
    return CONST_METRIC_LABEL_OTHER


def backend_name(served_by: str | None) -> str:
    """A serving backend's short name: its host's first label, e.g. `ollama-16gib` or `ollama-0`."""
    if not served_by:
        return ""
    from devops_cli.http.urls import extract_domain_target

    host = extract_domain_target(served_by) or served_by
    return host.split(".", 1)[0]


def backend_label(served_by: str | None, served_model: str | None = None) -> str:
    """Serving backend label: `backend_name(served_by)`, else the LiteLLM provider prefix of
    `served_model`, else empty."""
    name = backend_name(served_by)
    if name:
        return name
    prefix, sep, _ = (served_model or "").strip().partition("/")
    return prefix if sep and prefix else ""


__all__ = [
    "AI_CALL_PATHS",
    "AI_CALL_PATH_CHAT",
    "AI_CALL_PATH_EMBEDDINGS",
    "AI_CALL_PATH_KILO_CLI",
    "AI_CALL_PATH_PYDANTIC_AI",
    "AI_CALL_PATH_STREAM",
    "AI_CAPABILITY_GATE_TOTAL",
    "AI_CHAT_DURATION",
    "AI_GATEWAY_FAILOVERS_TOTAL",
    "AI_GATEWAY_HEALTHY",
    "AI_GATEWAY_PROBE_DURATION",
    "AI_GATEWAY_SLOT_WAIT",
    "AI_JSON_REPAIRS_TOTAL",
    "AI_LENS_TOTAL",
    "AI_MODEL_ANSWERS_TOTAL",
    "AI_MODEL_CALL_SLOT_WAIT",
    "AI_MODEL_CALL_SLOT_WAITING",
    "AI_OLLAMA_SLOT_WAIT",
    "AI_PREWARMS_TOTAL",
    "AI_REQUESTS_TOTAL",
    "AI_SPEND_USD_TOTAL",
    "AI_STRUCTURED_ATTEMPTS_TOTAL",
    "AI_TOKENS_TOTAL",
    "BRAIN_CACHE_TOTAL",
    "BRAIN_CLIENT_CALLS_TOTAL",
    "BRAIN_CONFLICTS_OPEN",
    "BRAIN_ENTRIES",
    "BRAIN_ENTRIES_CHANGED_TOTAL",
    "BRAIN_FIRST_READS_TOTAL",
    "BRAIN_GITHUB_REQUESTS_SAVED_TOTAL",
    "BRAIN_HASH_BYTES",
    "BRAIN_HASH_TOTAL_BYTES",
    "BRAIN_JOB_EXPOSED_TOTAL",
    "BRAIN_JOB_WRONG_FLAGS_TOTAL",
    "BRAIN_KEYS_REMOVED_TOTAL",
    "BRAIN_MCP_REQUESTS_TOTAL",
    "BRAIN_MCP_REQUEST_DURATION_SECONDS",
    "BRAIN_PENDING",
    "BRAIN_PROPOSALS_TOTAL",
    "BRAIN_PROPOSAL_OLDEST_AGE_SECONDS",
    "BRAIN_READS_TOTAL",
    "BRAIN_REFERENCES_TOTAL",
    "BRAIN_REVIEW_QUEUE_DEPTH",
    "BRAIN_REVIEW_TOTAL",
    "BRAIN_SYNC_LAG",
    "BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS",
    "BRAIN_TASK_MODE",
    "BRAIN_TASK_RUNS_TOTAL",
    "BRAIN_WRITES_TOTAL",
    "COMMAND_DURATION",
    "COMMAND_TOTAL",
    "DECISION_POINT_DURATION",
    "DECISION_POINT_FAILED_TOTAL",
    "DECISION_POINT_TOTAL",
    "DEPENDENCIES_LIBYEARS",
    "DEPENDENCIES_OUTDATED",
    "DEPENDENCIES_TRACKED",
    "DEPENDENCY_UPDATE_OLDEST_PENDING_SECONDS",
    "DOCS_FINDINGS_TOTAL",
    "EMBEDDING_CACHE_LOOKUPS_TOTAL",
    "EMBEDDING_CACHE_SIZE",
    "FINDINGS_TOTAL",
    "GITHUB_GRAPHQL_POINTS_TOTAL",
    "GITHUB_LEDGER_LOCK_WAIT_SECONDS",
    "GITHUB_PACE_WAIT_SECONDS",
    "GITHUB_RATE_LIMIT_LIMIT",
    "GITHUB_RATE_LIMIT_REMAINING",
    "GITHUB_RATE_LIMIT_RESET",
    "GITHUB_RATE_LIMIT_USED",
    "GITHUB_REQUESTS_TOTAL",
    "GITHUB_SESSION_REQUEST_SECONDS",
    "GITHUB_THROTTLE_WAIT",
    "HELP_REQUESTS_TOTAL",
    "INFRA_DRIFT_HOSTS",
    "INFRA_RUNS_TOTAL",
    "INSTRUMENTS",
    "PAGE_TEXT_FETCHES_TOTAL",
    "PROJECT_COMMITS",
    "PROJECT_ITEMS",
    "PROJECT_ITEM_LABELS",
    "PROJECT_PRS",
    "PROJECT_REVIEW_NARRATIVE_TOTAL",
    "PROJECT_STARS",
    "PROJECT_TRAFFIC_CLONES",
    "PROJECT_TRAFFIC_CLONES_UNIQUES",
    "PROJECT_TRAFFIC_PATHS",
    "PROJECT_TRAFFIC_REFERRERS",
    "PROJECT_TRAFFIC_VIEWS",
    "PROJECT_TRAFFIC_VIEWS_UNIQUES",
    "QDRANT_RETRIES_TOTAL",
    "RAG_DRIFT_DETECTED",
    "RAG_DRIFT_SCORE",
    "RAG_EMBEDDING_BATCH_RESIZES_TOTAL",
    "RAG_EMBEDDING_BATCH_SIZE",
    "RAG_INGEST_LAST_SUCCESS_TIMESTAMP",
    "RAG_INGEST_RUNS_TOTAL",
    "RAG_INVESTIGATIONS_TOTAL",
    "RAG_QUERY_DURATION",
    "RAG_RERANK_TOTAL",
    "RAG_STOPS_TOTAL",
    "REPOS_DRIFT_ROWS",
    "RESEARCH_OPEN_FINDINGS",
    "REVIEW_DURATION",
    "ROADMAP_AGE_LABELS",
    "ROADMAP_AGING_ITEMS",
    "ROADMAP_ALTERNATIVES_OLDEST_CHECK_AGE",
    "ROADMAP_ALTERNATIVES_SEARCHES",
    "ROADMAP_ALTERNATIVES_TOTAL",
    "ROADMAP_ALTERNATIVES_UNCHECKED_ITEMS",
    "ROADMAP_CLAIMS",
    "ROADMAP_CLAIM_AGE",
    "ROADMAP_COMMENT_REPEATS_REFUSED_TOTAL",
    "ROADMAP_CONFLICTED_PULLS",
    "ROADMAP_INBOX_ITEMS",
    "ROADMAP_INTAKE_CANDIDATES_TOTAL",
    "ROADMAP_ISSUE_BRANCHES",
    "ROADMAP_ITEMS",
    "ROADMAP_ITEM_AGE",
    "ROADMAP_OLDEST_ITEM",
    "ROADMAP_P0_INFLOW_TOTAL",
    "ROADMAP_PAGE_FETCHES_TOTAL",
    "ROADMAP_PARKED_ITEMS",
    "ROADMAP_PERSON_CAUSE_AGE",
    "ROADMAP_PERSON_CAUSE_INFLOW_TOTAL",
    "ROADMAP_PERSON_CAUSE_OUTFLOW_TOTAL",
    "ROADMAP_RECORD_LOST_EDIT_TOTAL",
    "ROADMAP_RECORD_REPAIRS_TOTAL",
    "ROADMAP_REFINE_COMMENTS_CAPPED_TOTAL",
    "ROADMAP_RESOLVE_ANSWERS_TOTAL",
    "ROADMAP_RETITLE_ERRORS_TOTAL",
    "ROADMAP_RETITLE_FAULTS_TOTAL",
    "ROADMAP_RETITLE_FIXES_TOTAL",
    "ROADMAP_RETITLE_FIX_LAG_SECONDS",
    "ROADMAP_ROW_INTERVAL_SECONDS",
    "ROADMAP_ROW_QUEUE_ITEMS",
    "ROADMAP_ROW_SECONDS",
    "ROADMAP_ROW_USEFUL_TOTAL",
    "ROADMAP_RUN_LAST_PAUSED_TIMESTAMP",
    "ROADMAP_SHELL_CALLS_TOTAL",
    "ROADMAP_STAGE_TOTAL",
    "ROADMAP_STALLED_ITEMS",
    "ROADMAP_STEP_SECONDS",
    "ROADMAP_SWEEP_LAST_SUCCESS_TIMESTAMP",
    "ROADMAP_TOOL_ANSWER_CHARS",
    "ROADMAP_TOOL_CALLS_PER_RUN",
    "ROADMAP_TOOL_CALLS_TOTAL",
    "ROADMAP_TOOL_CUTS_TOTAL",
    "ROADMAP_TOOL_LIMIT_HITS_TOTAL",
    "SERVICE_BUDGET_WAIT_SECONDS",
    "SERVICE_FIX_CHECKS_JOBS_TOTAL",
    "SERVICE_IMPLEMENT_CONSECUTIVE_FAILURES",
    "SERVICE_IMPLEMENT_FAILURES_TOTAL",
    "SERVICE_IMPLEMENT_HOLD_START_TIMESTAMP",
    "SERVICE_IMPLEMENT_JOBS_TOTAL",
    "SERVICE_IMPLEMENT_REPAIR_ROUNDS_TOTAL",
    "SERVICE_IMPLEMENT_TOKENS_TOTAL",
    "SERVICE_JOBS_TOTAL",
    "SERVICE_JOB_RETRY_AFTER_SECONDS",
    "SERVICE_JOB_SUSPENDED",
    "SERVICE_SERIES_NAMES",
    "SERVICE_STAGE_JOBS_TOTAL",
    "SERVICE_WEBHOOK_DELIVERY_FAILURES",
    "STORE_PENDING_UPLOADS",
    "SUBCOMMAND_DURATION",
    "SUBPROCESS_DURATION",
    "TELEMETRY_TESTS_TOTAL",
    "TF_DRIFT_CHANGES",
    "THREAT_INTEL_LOOKUPS_TOTAL",
    "UPSTREAM_COMPONENT_STATUS",
    "UPSTREAM_SERVICE_STATUS",
    "USAGE_ERROR_TOTAL",
    "VALKEY_CACHE_ERRORS_TOTAL",
    "VULNERABILITY_LOOKUPS_TOTAL",
    "WEBHOOK_UNRESOLVED_DELIVERIES",
    "WEB_SEARCHES_TOTAL",
    "Instrument",
    "InstrumentKind",
    "backend_label",
    "backend_name",
    "bounded_label",
    "bounded_model_label",
    "caller_label",
    "emit",
    "emit_primed",
    "prime_counter",
    "sent_series",
    "validate_ai_call_path",
]


SERVICE_SERIES_NAMES: Final[frozenset[str]] = frozenset(
    {
        CONST_SERVICE_METRIC_BUDGET_LIMIT,
        CONST_SERVICE_METRIC_BUDGET_SPENT,
        CONST_SERVICE_METRIC_JOB_CREATE_REFUSED,
        CONST_SERVICE_METRIC_ROADMAP_ITEMS_CLOSED,
        CONST_SERVICE_METRIC_TRIGGERS,
        CONST_SERVICE_METRIC_WEBHOOK_DELIVERIES,
    }
)


def sent_series() -> frozenset[str]:
    """Return every metric name emitted by declared instruments or Service `/metrics`."""
    return frozenset(instrument.name for instrument in INSTRUMENTS) | SERVICE_SERIES_NAMES
