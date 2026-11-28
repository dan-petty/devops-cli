# DevOps CLI Telemetry & Distributed Tracing Reference

DevOps CLI instruments all CLI subcommands, background tasks, and AI pipeline stages
with distributed OpenTelemetry traces (`@trace_span`) and OTLP metrics.

---

## Prometheus Metric Instruments

Each command runs as its own short-lived process. An OpenTelemetry SDK `MeterProvider`
with `DELTA` aggregation temporality and `ExponentialBucketHistogramAggregation`
aggregates every counter, histogram, and gauge recording in memory over the command's
run and flushes one OTLP `/v1/metrics` batch when the command finishes (`shutdown()`).
A command that runs longer, such as the command of a Job pod, also flushes every
60 s from its first metric on (`OTEL_METRIC_EXPORT_INTERVAL` sets the interval in milliseconds).
SIGTERM flushes once more before the process stops as it did with no handler (#5916).
`devops serve --service` is one long process, so it also flushes when each lane batch
ends. One flush runs at a time, so the deltas reach the collector in the order they
were collected.
The collector's `delta_to_cumulative` processor adds the deltas of each stream (its
resource, scope, metric and attributes) into a running total before Prometheus stores
it. Prometheus names a series by `service.name` (`job`), `service.instance.id`
(`instance`) and the metric's attributes. Prometheus sets `job` and `instance` from
the resource after it copies the attributes. So an attribute with either name is lost.
A job row is the `row` attribute. The metric Resource holds `service.name`,
`service.namespace`, `service.instance.id`, `os.type` and the `telemetry.sdk.*` keys
only (#4697). The collector keys a metric stream by every resource attribute, while
Prometheus keeps only `job` and `instance`, so a resource attribute such as
`host.name`, the pod name, would split one series into a stream that starts at zero
again. A devops-cli build from before #4697 still sends `host.name`, so the collector
deletes it from the metric Resource of the `devops-cli-otel` SDK before
`delta_to_cumulative` (`transform/metric_resource` in `otel/values.yaml` of the
environment tree, #5338).
An old and a new build of one workload then send one stream, and the alert
`DevopsCliMetricStreamsShareSeries` shows a second stream that remains.
The span and log Resource also holds `host.name`, which finds the pod of a
trace or a log line and splits no metric stream.
The standard `OTEL_RESOURCE_ATTRIBUTES` sets `service.instance.id`, and the metric
Resource keeps the value. Without that variable, `service.instance.id` is the host
name, which every command on the host shares. roadmap-service sets
`service.instance.id` to its pod name from the downward API (#6058): during the surge
release of #6107 the old and the new pod send at the same time, so each pod sends its
own stream, and a new pod starts a new series. Both CronJob templates set
`service.instance.id=devops-cli-job`, so the Job pods of the workload share one stream
and the series of `devops-cli-job` continues across them. Job pods that run at the
same time send into that one stream, so the collector drops a delta whose start time is
before the start of the stream, or that is not later than the last point of the stream.
`otelcol_deltatocumulative_datapoints{error!=""}` counts the dropped points.
The `/metrics` scrape adds the
label `pod`, so each pod has its own series there. A running total that starts again from
zero, for a new pod or for a stream that gets no delta for `max_stale` (`1h` in
`otel/values.yaml` of the environment tree), is a counter reset to `rate()` and
`increase()`.
A Job pod that ends before its first interval exports its metrics once, when it exits.
PromQL functions like `increase()` and `rate()` drop series that contain only one sample.
So the collector sends the running totals to the OTLP receiver of Prometheus
(`otlp_http/prometheus` in `otel/values.yaml` of the environment tree), which gets
the start time of each point.
With `enable-feature: created-timestamp-zero-ingestion` in
`monitoring/prometheus-values.yaml` of the environment tree, Prometheus writes a
zero-value sample at the start
time of each new stream, so `increase()` counts its first value. A zero sample older than
the last sample of its series is refused. The `/metrics` scrape gets no such sample.

The Service starts each label set of its counters at zero (#3495). So the first count
of a label set is in its series. The exception is
`devops_cli_service_identity_refused_total`: its label set starts with the
first refusal. A pod loses a count that it makes before its first scrape, because
`increase()` does not count the first sample of a series. The labels of
`devops_cli_service_implement_failures_total` are `class` and `repo`. The labels of
`devops_cli_service_jobs_total` are `repo`, `lane`, `row` and `result`.
The labels of `devops_cli_service_implement_jobs_total` are `repo`, `item_class` and `result`.
The labels of `devops_cli_service_stage_jobs_total` are `repo`, `result` and `class`
(#4559). A stage Job sends its own series with the job `roadmap-stage`.
The labels of `devops_cli_service_implement_repair_rounds_total` and
`devops_cli_service_implement_tokens_total` are `repo` and `item_class`.

A gauge holds a snapshot, such as a project metric that the roadmap Service sends
every 15 minutes. Prometheus finds a plain selector only within five minutes of a
sample, so a dashboard reads a gauge with `last_over_time(<metric>[$__range])`, and
no gauge name ends in `_total`, which Prometheus keeps for counters.
The roadmap Service and `devops gh metrics --emit-telemetry` send the six
`devops_cli_project_traffic_*` gauges. The traffic endpoints need Administration
read, and each installation token of the Service asks for it. When GitHub refuses
the traffic of a repository, the process logs one warning that names the permission,
sends no traffic gauge for that repository, and does not ask again until it restarts.
Each `devops_cli_project_*` series carries the casefolded `owner/name` of its
repository as `repo`, because the metrics row sends the snapshots of several
repositories from one process. With `--emit-telemetry`, `devops gh metrics`
refuses `--milestone` and a `--limit` other than its default, so no filtered
snapshot enters these series.
Prometheus 3 stores each histogram as a
native histogram under the instrument's own name, with no `_bucket`, `_sum` or
`_count` series; query it with `histogram_quantile`, `histogram_avg` and
`histogram_count`.
Each metric is an entry of `INSTRUMENTS` in
`src/devops_cli/telemetry/instruments.py`, which gives its kind, and is sent with
`emit()`. `tests/test_telemetry_instruments.py` fails on a metric that a module
writes by name.
`devops telemetry connect` points devops-cli at the cluster's collector.

| Metric Name | Type | Unit | Description |
|---|---|---|---|
| `devops_cli_command_total` | Counter | `1` | Commands run, by command and status. |
| `devops_cli_command_duration_seconds` | Histogram | `s` | Command wall time, by command. |
| `devops_cli_usage_error_total` | Counter | `1` | Usage errors of the CLI, by kind (such as unknown_command or unknown_option), command path below devops and caller: person, agent, ci or mcp. |
| `devops_cli_subcommand_duration_seconds` | Histogram | `s` | Sub-command wall time, by command group, sub-command (the command path below devops, such as pr threads reply) and status: ok or error. |
| `devops_cli_subprocess_duration_seconds` | Histogram | `s` | Wall time of a program that devops-cli ran, by program and status: ok or error. |
| `devops_cli_telemetry_tests_total` | Counter | `1` | Test points that devops telemetry test sent, to show that metrics reach the collector. |
| `devops_cli_ci_checks_total` | Counter | `1` | Checks that devops ci ran, by step and outcome: pass or fail. |
| `devops_cli_ci_gate_slot_wait_seconds` | Histogram | `s` | Time a gate run waited for a free gate slot before its checks started. |
| `devops_cli_review_duration_seconds` | Histogram | `s` | Review wall time, by target type. |
| `devops_cli_findings_total` | Counter | `1` | Review findings, by producer, severity and status. |
| `devops_cli_ai_requests_total` | Counter | `1` | LLM calls and embedding requests, by operation (chat or embeddings), provider, model, server, serving backend, whether the cache answered and row: the job row that sent the request. |
| `devops_cli_ai_tokens_total` | Counter | `1` | LLM and embedding tokens, by operation (chat or embeddings), type (prompt or completion), provider, model, server, backend, row and local: true when a local model ran them. |
| `devops_cli_ai_spend_usd_total` | Counter | `USD` | Approximate LLM and embedding spend, by operation, provider, model, server, backend and row. Each request that a model answers adds to it, and a local request adds 0. A hosted gateway call is priced at the deployment model that the gateway names, and its model label is the model that the client asked for, such as the route name. A prompt token that the provider read from its cache costs the cached input rate of the model. |
| `devops_cli_ai_model_answers_total` | Counter | `1` | Model replies of an agent run, one for each model request, by the model that the client asked for (asked), the model that the reply names (answered), whether they differ (fallback: true when a gateway fallback answered) and the job row that sent the request (row). A slot that reads one model while another answers shows as fallback true. |
| `devops_cli_ai_json_repairs_total` | Counter | `1` | LLM JSON replies repaired after strict parsing failed, by entry point source. |
| `devops_cli_ai_gateway_slot_wait_seconds` | Histogram | `s` | Time a chat call to the LLM gateway waited in this process for one of the gateway's backend slots, by outcome: ok once it held one, or timeout. |
| `devops_cli_ai_ollama_slot_wait_seconds` | Histogram | `s` | Time a call to Ollama waited in this process for a slot on one of its nodes, by priority (high, normal or as_available) and outcome: ok once it held one, or timeout. |
| `devops_cli_ai_chat_duration_seconds` | Histogram | `s` | LLM chat call wall time, by provider and model, from the request to the reply. A gateway call's time includes its wait for a backend slot. |
| `devops_cli_ai_structured_attempts_total` | Counter | `1` | Structured-output attempts, by model and outcome: valid when the reply matched its schema, else invalid. Each invalid attempt but the last is retried. |
| `devops_cli_ai_prewarms_total` | Counter | `1` | devops ai prewarm runs, by model (a model that no server reports shows as other), evict (true when the run unloaded the model) and outcome: ok or failed. |
| `devops_cli_ai_gateway_probe_duration_seconds` | Histogram | `s` | Time a health probe of the LLM gateway took. |
| `devops_cli_ai_gateway_healthy` | Gauge | `1` | Whether the last health probe of the LLM gateway passed: 1, or 0. |
| `devops_cli_ai_gateway_failovers_total` | Counter | `1` | Failovers of a gateway model alias to its fallback, by virtual model and simulate: true for a simulated failover. |
| `devops_cli_ai_capability_gate_total` | Counter | `1` | Failovers to a model below the capability tier of their role, by role, model and decision: rejection when the gate refused it, or override when --force let it through. |
| `devops_cli_ai_lens_total` | Counter | `1` | Persona lens selections, by caller (chat), lens (one of the six Persona values or none) and source: flag, rule or default. |
| `devops_cli_rag_query_duration_ms` | Histogram | `ms` | RAG retrieval time, by stage: embedding, search, ranking, or total for the whole query. |
| `devops_cli_qdrant_retries_total` | Counter | `1` | Qdrant requests retried after a transient error, by operation and error type. |
| `devops_cli_rag_points` | Gauge | `1` | Points stored in RAG vector collections, by collection. |
| `devops_cli_github_requests_total` | Counter | `1` | GitHub requests the rate limiter paced, each attempt and retry once, by resource, method, status, repo and row. The resource is the rate limit resource the request spends, such as core, graphql or search. The method is the HTTP method; a GraphQL request is a POST, and a gh command other than gh api is a POST when it writes and a GET when it reads. The status is the HTTP status of the answer, such as 200 or 304. It is none for a gh command or for an attempt that got no answer. The repo is the repository of the roadmap Service worker that sent the request, one of service.repos, and the row is the job row that sent it, such as metrics, intake, refine or alternatives, or the loop of the Service: poll or webhook for the own reads of a round, and idle_check for the read of the open work after a round (#6012). Each is other outside a worker, and a request of a worker always names a row. A gh command and a request of the GitHub session both count. A gh command counts once, also when gh reads many pages for it; devops gh api --paginate reads a REST GET through the GitHub session, so each page counts. The counter holds every attempt. The request budget of the Service leaves out the attempts with status 304, as GitHub does not count them against its rate limit. |
| `devops_cli_github_throttle_wait_seconds` | Histogram | `s` | Time devops-cli waited before it sent a refused GitHub request again, by resource: one observation for each throttle. GitHub refused the request with a rate limit, or the GitHub session got a 5xx for a read. |
| `devops_cli_github_graphql_points_total` | Counter | `1` | GraphQL points that GitHub reported each answer cost in its rateLimit field. |
| `devops_cli_github_rate_limit_limit` | Gauge | `1` | GitHub API rate-limit ceiling reported by GitHub for the active identity, by resource. |
| `devops_cli_github_rate_limit_remaining` | Gauge | `1` | GitHub API rate-limit requests or points remaining in the active window, by resource. |
| `devops_cli_github_rate_limit_used` | Gauge | `1` | GitHub API rate-limit requests or points spent in the active window, by resource (ADR 0026 trigger: one hour above 2,500 on devops_cli_github_rate_limit_used{resource="graphql"} for one job). |
| `devops_cli_github_rate_limit_reset_seconds` | Gauge | `s` | Unix epoch time when the active GitHub API rate-limit window resets, by resource. |
| `devops_cli_web_searches_total` | Counter | `1` | Web search attempts, by the provider that ran (the backend, or none) and the result: ok for a provider that returned hits, empty for one that returned none, the HTTP status of a provider that refused the search, such as 402 when the account has no credits or 429 at its rate limit, degraded for a reply that the provider could not read, error for a provider that did not answer, refused for a query that the guard stopped or an address that the egress check refused, and exhausted for a search that no provider answered. The backend of the last two is none. |
| `devops_cli_crawl4ai_fetches_total` | Counter | `1` | Page text fetches through the Crawl4AI service, by result: ok, the HTTP status of a fetch that the service refused, such as 401 for a wrong token, 429 at its rate limit or 504 when the page took too long, or error for a fetch that got no answer or a reply that is not page text. A page URL that the client refuses before it sends a request does not count. |
| `devops_cli_roadmap_refine_comments_capped_total` | Counter | `1` | Refine comments that the cap on refine's comments on one item in 24 hours stopped: one count for each newest comment on an item that the cap left with no answer. The item waits on a person and takes no place under the round's limit. A later round that finds no newer comment on the item does not count it again. |
| `devops_cli_roadmap_comment_repeats_refused_total` | Counter | `1` | Comments of a roadmap job that the store did not post, by row: the same text, with its commits, digests and run IDs left out, is in the job's trailing run of comments on the item and is less than 7 days old. The label row names the job: retitle, refine, alternatives, intake, stage or implement, so the counter has at most 6 series. |
| `devops_cli_roadmap_record_repairs_total` | Counter | `1` | Repairs of lost job record marks in the GitHub store after a parallel write, by method and mark. A repair reads the issue again, merges the missing mark, and writes again. |
| `devops_cli_roadmap_record_lost_edit_total` | Counter | `1` | Edits of a person to the text outside an issue's job record block that the store restored after an update. |
| `devops_cli_roadmap_alternatives_total` | Counter | `1` | Checks of open items for an open tool that covers them, by verdict: covers, partly, none, not-applicable, rejected or in-use. One count for each check that the alternatives job writes to an item. A check that fails, or that the job skips because a person changed the item, counts nothing. |
| `devops_cli_roadmap_alternatives_unchecked_items` | Gauge | `1` | Open items that the alternatives check can take and has not checked, by repo. An item in the retry delay after a failed check counts. An item in progress or from an author with no write access does not. The Service sends it at the start of each round of the check. |
| `devops_cli_roadmap_alternatives_oldest_check_age_seconds` | Gauge | `s` | Age of the oldest alternatives check among the items that the check can take, by repo. The age is the time since the check was written. Not sent while no such item has a check. |
| `devops_cli_roadmap_alternatives_searches` | Histogram | `1` | Web searches that a provider answered for one alternatives check, by verdict. One observation for each check that the alternatives job writes. A search that no provider answered does not count. A check that the job skips for its item class runs no search and observes 0. |
| `devops_cli_roadmap_conflicted_pulls` | Gauge | `1` | Open ready delivery pull requests that GitHub reports with merge conflicts against the default branch, by repo. The Service sends it at the end of each round of the row watch. A pull request whose mergeable state GitHub has not computed does not count. |
| `devops_cli_roadmap_page_fetches_total` | Counter | `1` | Calls of the tool fetch_page in refine's investigation, in the alternatives check, and in stage research, by toolset (refine, alternatives or stage) and result: ok for a page whose text the tool returned, refused for a URL that the tool refused before any request (not https, not named by a search result or by the item text, or not on a public host), limit for a call over the limit of fetches for one item, and error for a fetch that failed. The fetches that reach the Crawl4AI service also count in devops_cli_crawl4ai_fetches_total. |
| `devops_cli_roadmap_stage_plan_record_total` | Counter | `1` | Uses of the plan file of the stage job, by result: hit for a plan that the job read from the file and so sent the planner no request, miss for an item with no file of its key, and written for a plan that the job wrote to the file. A miss that plans adds one to miss and one to written. The hit rate is hit divided by the sum of hit and miss. |
| `devops_cli_roadmap_stage_jev_total` | Counter | `1` | The Jev tier choice of the stage job for each item, by choice: `deepseek` or `sonnet` for the tier that Jev picked in the shadow call of `roadmap.stage.jev_shadow`, and `error` for a call that failed. The call changes no plan; the counter is a record for a later comparison. 3 series. |
| `devops_cli_decision_point_total` | Counter | `1` | Decisions of a registered decision point (ADR 0020, #4847), by point, resolver (rule, model or fallback), band (continue, review or flag, or none for a fallback) and mode (shadow, rule or on). A point in the mode off, and a point with no rule while ai.decision_model is empty, count nothing. A point writes only the resolvers that it has: one resolver besides the fallback gives 8 series, a rule and a model give 14 across shadow and on, and a point that supports rule mode adds 4 series (18 total). The registry refuses a catalogue of more than 110 series: 92 from ADR 0020 section 7 (60 for the first catalogue, 24 for the three brain.* points and 8 for resolve.question_class) plus 18 for implement.extension. The registry holds stage.verify_screen (8 series), alternatives.reply_fixable (8 series), brain.reference_relevance (8 series), and implement.extension (18 series). The decision record and the outcome record of each decision are log lines that share an identifier, and their join gives the false-clear rate of a point. |
| `devops_cli_decision_point_duration_seconds` | Histogram | `s` | Seconds from the request of a decision to its answer, by point and resolver (rule, model or fallback). One observation for each decision of a point in the modes shadow and on. A point adds at most 3 series, one for each resolver of its chain. |
| `devops_cli_decision_point_failed_total` | Counter | `1` | Requests of a decision point that failed, by point and error: timeout, model_error, parse, secret, no_cuts, model_mismatch or other. One count for each failed request. A point adds at most 7 series. |
| `devops_cli_roadmap_stage_total` | Counter | `1` | Items that a stage round handled, one count for each item, by repository and result: staged for an item written as a branch and a draft pull request, needs_split for an item stopped on a task group over the budget, failed for an item that failed in the plan or in the writes, degenerate for an item whose plan reply was a placeholder in every text (the job sent no second request), and skipped for an item the job left out with a reason. The label reason names the rule of a skipped item, such as title_type, held, failed_lately, queue_full, returned or rejected, and is none for the other results. A plan with no write counts nothing. |
| `devops_cli_roadmap_fix_checks_total` | Counter | `1` | Rewrites applied to fix mechanical stage gate problems, by site and path. |
| `devops_cli_roadmap_fix_plan_total` | Counter | `1` | Attempts of the step fix-plan on a plan pull request with the label verdict/fix-plan, one count for each attempt, by repository and result: revised for a pushed revision with fewer open findings, cleared for a pushed revision with no open finding left (the label goes), regated for a pushed plan that passes the checks in place of a head that they refused, dismissed for a head with no open finding (the label goes, no push), unchanged for a revision that is not better, stopped for a false premise, an open blocker or a head over the budget, failed for a step that failed before a plan to push existed, unreadable for a plan that the plan reader refused (no attempt and no result line), unreadable_findings for a comment with an unreadable finding line (the label stays, no push), timeout for an attempt that spent the time budget of the step or that SIGTERM ended after the budget, at the deadline of its Job (no push), and evicted for an attempt that an eviction, a node drain or a stop of the Service ended (no result line; the first 3 on a head use no attempt). |
| `devops_cli_roadmap_tool_calls_total` | Counter | `1` | Tool calls of the roadmap planner and verifier, by tool, row, toolset and outcome. The outcome ok is a call that gave its result. The outcome empty is a call that ran and found nothing, such as a search with no match. The outcome error is a call that could not run or got no answer. The row is the job row of the run: stage for the planner, stage_verify for the verifier. Each run adds 0 for every tool of its toolset before its first model request. So a tool that no run calls keeps a series. |
| `devops_cli_roadmap_tool_answer_chars` | Histogram | `{char}` | Characters in the answer of each tool call of the roadmap planner and verifier, after the cut of the tool, by tool, row and toolset. The text of a refusal counts. A call that got no answer adds no observation. |
| `devops_cli_roadmap_tool_calls_per_run` | Histogram | `{call}` | Tool calls of each run of the roadmap planner and verifier, by row and toolset. A run that raised because a model call failed adds no observation. |
| `devops_cli_roadmap_tool_limit_hits_total` | Counter | `1` | Runs of the roadmap planner and verifier whose tools ended on a limit, by row, toolset and limit. The limit calls means fewer tool calls were left than a turn needs. The limit requests means one model request was left. The limit window means the messages filled the context window. One count for each run. |
| `devops_cli_roadmap_tool_cuts_total` | Counter | `1` | Tool answers that a cap of the roadmap planner or verifier cut, one count for each answer that lost text, by tool, row, toolset and cap: lines for CONST_ROADMAP_REFINE_TOOL_MAX_LINES, chars for CONST_ROADMAP_REFINE_TOOL_MAX_CHARS, spec for CONST_ROADMAP_STAGE_SPEC_MAX_CHARS, log for CONST_ROADMAP_STAGE_LOG_MAX_COUNT, and map for CONST_ROADMAP_STAGE_MAP_MAX_FILES. An answer that no cap cut adds nothing. |
| `devops_cli_roadmap_item_age_seconds` | Gauge | `s` | Age of the oldest open roadmap item in each phase, by repo and phase. The age is the time since the event that set the phase. Zero when no item is in the phase. |
| `devops_cli_roadmap_oldest_item_number` | Gauge | `1` | Issue number of the oldest open roadmap item in each pair of repo and phase. The pair is the one that devops_cli_roadmap_item_age_seconds reports. Zero when no item is in the phase. |
| `devops_cli_roadmap_items` | Gauge | `1` | Open roadmap items counted by repo and phase, from the listing snapshot. A label set that goes away gets 0 once. |
| `devops_cli_roadmap_stalled_items` | Gauge | `1` | Stalled open roadmap items counted by repo and phase. An item is stalled when its phase age is over the stall limit, no unit runs, it has no person cause and no claim. |
| `devops_cli_roadmap_claim_age_seconds` | Gauge | `s` | Age of the oldest claim on an open roadmap item, by repo. The age is the time since the owner label was set. Zero when no open item holds a claim. |
| `devops_cli_roadmap_claims` | Gauge | `1` | Open roadmap items counted by repo and claimant kind (`service`, `agent` or `human`). Each round sends 0 for a kind that holds no open item, so the count stays current. |
| `devops_cli_roadmap_inbox_items` | Gauge | `1` | Lines of the inbox of a repository that wait for a person, by repo and kind: blocked, refine, split, alternatives, failed, stage_retry, claim and labels. The kind queue is not counted, and an item adds one line for each kind that it matches. The metrics row of the Service and the inbox command send the count of each kind. One repository adds at most 8 series, so seven repositories add at most 56 series. |
| `devops_cli_roadmap_person_cause_inflow_total` | Counter | `1` | Items that a typed person cause added to the roadmap, one count for each item, by repo and cause: premise_reject, owner_question, supervise_cap, watch_cycles, refine_wait or intake_duplicate. One repository adds at most 6 series. |
| `devops_cli_roadmap_person_cause_outflow_total` | Counter | `1` | Items that a typed person cause closed or released, one count for each item, by repo and cause: premise_reject, owner_question, supervise_cap, watch_cycles, refine_wait or intake_duplicate. One repository adds at most 6 series. |
| `devops_cli_roadmap_person_cause_age_seconds` | Gauge | `s` | Age of the oldest open roadmap item that a typed person cause holds, by repo and cause: premise_reject, owner_question, supervise_cap, watch_cycles, refine_wait or intake_duplicate. Zero when no open item is in the pair. One repository adds at most 6 series. |
| `devops_cli_roadmap_row_seconds` | Histogram | `s` | Seconds that a roadmap row took to run, one sample for each run, by repo, row and result: success, error or stopped, and by lane in a round of the Service. A row that is not due, that the failure ledger suspends, or that a clone failure keeps from running adds no sample. One repository adds at most 39 series: 13 rows and 3 results, because the default lane of a row has the name of the row. |
| `devops_cli_roadmap_row_queue_items` | Gauge | `1` | Items in the queue of a roadmap row, by repo and row, as the last successful round of the row counted them from the listing that it read (#5470). The rows intake, stage, fix_plan, refine and alternatives send it. A round that fails or reads no listing sends nothing. One repository adds at most 5 series. |
| `devops_cli_roadmap_row_interval_seconds` | Gauge | `s` | Seconds from the start of a round of a roadmap row to the start of its next round, by repo and row: the backlog interval while the queue holds the backlog threshold or more items, else the interval of the settings of the row (#5470). It is sent with devops_cli_roadmap_row_queue_items. One repository adds at most 5 series. |
| `devops_cli_roadmap_step_seconds` | Histogram | `s` | Seconds that one step of a roadmap job took, one sample for each call of the step, by repo, row, step and result: ok or error. The labels are those of devops_cli_roadmap_row_seconds with a step. The stage row sends select, plan, gate, review and apply. The implement row sends checks and publish with the same labels (#4067): checks is one call of the scoped checks with its fix rounds, and publish is the push of the branch with the scoped checks left out. The push of a stop is not timed. A refused reply adds a second plan sample and a second gate sample, so a sample is one call and not one item. A gate that finds a problem has the result ok. A job with no review model adds no review sample. One repository adds at most 10 series for the stage row (5 steps and 2 results) and 4 series for the implement row (2 steps and 2 results): 14 series. The histogram buckets add none. |
| `devops_cli_roadmap_intake_candidates_total` | Counter | `1` | Candidates that an intake round decided, one count for each candidate, by repo and result: placed, duplicate, skipped or failed. A candidate that is placed and that the model flags as a possible duplicate counts as duplicate and not as placed: intake still places it. A candidate whose item a person changed since the plan counts as skipped, and the next plan decides it again. A candidate whose write failed counts as failed. A rate limit or an authentication error ends the round, and the candidates after it count nothing. The round sends 0 for the four results before its first candidate. One repository adds 4 series. |
| `devops_cli_roadmap_jev_completeness_total` | Counter | `1` | Decisions of the Jev completeness check of a draft pull request, one count for each check, by outcome: passed (Jev found each acceptance criterion delivered), held (Jev doubts a criterion or the tests, so the draft stays a draft), error (Jev gave no answer, so the draft stays a draft) or skipped (the issue lists no criterion or too many, or the diff is too large). A check adds 1 to its outcome and 0 to the other three, so the four series exist from the first check. The check runs only when the setting roadmap.stage.jev_completeness is true. Series: 4 for each scraped pod. |
| `devops_cli_roadmap_intake_jev_fields_total` | Counter | `1` | Proposal fields that intake asked Jev for (#4298, #4395), one count for each field of each candidate, by field and outcome. The field is type, priority, value, effort or duplicate. Each mode of roadmap.intake.jev has its own outcomes. With on: jev when the field comes from the answer of Jev, or fallback when a Jev error, a timeout or a low confidence left the proposal to the triage model; a proposal falls back as a whole, so its fields all count fallback. With shadow, the triage model gives every label and Jev decides nothing: agree when the Jev answer equals the triage answer, differ when it does not, or jev_error when a Jev error or a timeout left the field with no answer. The type counts only for a candidate whose title gives no type, and the duplicate counts only for a candidate with a nearest item. Nothing counts while the setting is off. The metric adds at most 25 series: 5 fields and 5 outcomes. One mode writes 10 (on) or 15 (shadow) of them. |
| `devops_cli_roadmap_implement_extension_total` | Counter | `1` | Decisions of the rule implement.extension (#4394), one count for each time an implement step reaches its token budget, by decision: extended (the step got its one extension) or halted (the step stopped with the class limit_reached). A step that reaches the end of its extension counts halted, so one step counts at most two decisions. A decision adds 1 to its series and 0 to the other, so both series exist from the first decision. The metric adds 2 series. |
| `devops_cli_roadmap_stage_gate_extension_ends_total` | Counter | `1` | Ends of the extra return of a stage reply (#4851), one count for each extended decision, by result: passed or refused when the checks judged the reply of the extra return, or ended when the run ended before that (a stop of the Service, a provider error, a broken schema or a reply of placeholders). The metric adds at most 3 series. |
| `devops_cli_roadmap_stage_gate_extension_total` | Counter | `1` | Decisions on a stage reply that the checks refused at the last return of roadmap.stage.gate_returns (#4851), by result: extended (the reply got one more return), used (the item used its extra return), first (no return compares two replies), stuck (a finding of the reply before stays) or never (a finding has a code that no saved return fixed). A rule decides with no model call. The metric adds at most 5 series. |
| `devops_cli_roadmap_stage_gate_problems` | Histogram | `1` | Findings of the stage checks in one reply of a plan, one observation for each reply that the checks judged, by repo and reply: 0 for the first reply of a plan run and 1 more for each return, so at most roadmap.stage.gate_returns plus roadmap.stage.gate_return_extensions plus 1 values (#4851, #5440). A reply that passes the checks observes 0. One repository adds at most 17 series, at the ceilings of the two settings. |
| `devops_cli_roadmap_stage_gate_refusals_total` | Counter | `1` | Replies of the stage model that a gate found a problem in, one count for each gate that found at least one problem in a reply, by repo and gate. A reply that two gates refuse adds 1 to each. The gates run again on the reply that answers a problem, so the count is of refused replies and not of refused items. One repository adds 18 series, one for each gate. |
| `devops_cli_embedding_cache_lookups_total` | Counter | `1` | Embedding cache lookups, one for each text that an embedding request gets, by result: hit or miss. A hit names its tier: memory for the cache of the process, valkey, or disk for the cache file that keeps the vectors of intake between runs. |
| `devops_cli_brain_cache_total` | Counter | `1` | Reads of the cached issue in the project brain (#6013), by row and result: hit when the brain answered, or miss when GitHub was read. |
| `devops_cli_brain_reads_total` | Counter | `1` | Reads of the project brain (#4668), by store (snapshot, fact, issue, or brain_index for the index of the alternatives results, #4676) and result: memory, local or shared for the tier that gave the value (local is the snapshot file of the process), source when no tier held it, fallback when the shared tier failed or its breaker was open, or when a brain-sync did not complete because the store of the index did not answer or is not configured, private for a repository that the shared tier does not hold, and unknown for a repository whose visibility is not known (its read failed, or a webhook delivery carried none and the process held none), whose shared copy is not used. |
| `devops_cli_brain_references_total` | Counter | `1` | Searches and links of the reference step of the alternatives check (#4672), by provider and result. The providers are github-code, github-repository, mcp-code for the optional MCP server, web for a documentation link among the sources of the check, and step for what the step counts for itself. A search adds 1 with hit, empty or failed, and a documentation page that cannot be read adds 1 with failed. A verified link adds 1 with verified in mode plan, or with linked when mode on writes it. An optional provider that is down at the start of a run adds 1 with unavailable. Under the provider step, a query that the guard of the web search refuses adds 1 with refused, a step that passes its time bound adds 1 with timeout, and a step whose work ends with an error adds 1 with failed. At most 20 series. |
| `devops_cli_brain_writes_total` | Counter | `1` | Writes of the project brain to the shared tier (#4668), by store and result: shared, unchanged when the shared snapshot already holds the same records, skipped while the tier failed, oversize for a value over 1 MiB or a snapshot over 128 MiB of record JSON, which stays local, older when the shared snapshot is newer or another writer won, or when the brain index holds the entry of a newer check (#4676), private, removed for the shared snapshot of a repository that became private or of a repository whose visibility read failed and whose last save is older than 30 minutes, and unknown for a repository whose visibility is not known (its read failed, or a webhook delivery carried none and the process held none), which writes nothing. |
| `devops_cli_valkey_cache_errors_total` | Counter | `1` | Commands of the Valkey cache tier that failed or that its open breaker did not send (#4668), by command (op) and error: timeout, connection, auth, reply, open, or budget for a load of a shared snapshot that passed its time budget. |
| `devops_cli_brain_github_requests_saved_total` | Counter | `1` | Listing pages of a full read that a process did not send because it took the shared snapshot (#4668), by store. |
| `devops_cli_brain_entries` | Gauge | `1` | Item entries that the brain index of a repository held when the last brain-sync of the alternatives row ended (#4676), by store (brain_index) and repo. |
| `devops_cli_brain_sync_lag_seconds` | Gauge | `s` | Time from the end of a brain-sync of a repository to the next one, which copies the alternatives results into the brain index (#4676), by store (brain_index) and repo. The bound is the interval of the alternatives row and the time of one round; a sync that does not complete records no value. |
| `devops_cli_brain_first_reads_total` | Counter | `1` | Alternatives checks whose item the brain index held no entry for, so the check ran with no entry of its item and wrote the first one (#4676), by row. |
| `devops_cli_embedding_cache_size` | Gauge | `1` | Embeddings that the memory cache of the process held after its last embedding request. |
| `devops_cli_rag_embedding_batch_size` | Gauge | `1` | Texts in each embedding request after the last change of the adaptive batch size. |
| `devops_cli_rag_embedding_batch_resizes_total` | Counter | `1` | Changes of the adaptive embedding batch size, by action: additive_increase after enough fast batches, or multiplicative_decrease after a slow or failed batch. |
| `devops_cli_rag_drift_score` | Gauge | `1` | Share of a project's files that changed, were added or were deleted since its last index, from its last drift check, by project. A drifted knowledge base scores 1. |
| `devops_cli_rag_drift_detected` | Gauge | `1` | Whether the last drift check of a project found drift in its files, its git head or its knowledge base: 1, or 0, by project. |
| `devops_cli_rag_investigations_total` | Counter | `1` | RAG context retrievals that finished, by outcome: found when they returned context, or empty. |
| `devops_cli_rag_stops_total` | Counter | `1` | Processes that turned RAG off for the rest of their run after an embedding failure. |
| `devops_cli_rag_ingest_runs_total` | Counter | `1` | RAG repository ingestion runs, by repo and result: success or error. |
| `devops_cli_rag_ingest_last_success_timestamp_seconds` | Gauge | `s` | Timestamp of the last successful RAG repository ingestion run, by repo. |
| `devops_cli_vulnerability_lookups_total` | Counter | `1` | Packages looked up in a vulnerability database, by source, status and batch: true when one batch request looked them up. |
| `devops_cli_threat_intel_lookups_total` | Counter | `1` | Domains that a threat-intelligence source was asked about, by source and status: ok, unavailable or failed. A domain that the cache answered is not counted. |
| `devops_cli_project_releases` | Gauge | `1` | Total project releases tracked, by repo. |
| `devops_cli_project_commits` | Gauge | `1` | Project commits count by repo and release. |
| `devops_cli_project_prs` | Gauge | `1` | Project pull requests merged by repo and release. |
| `devops_cli_project_ci_runs` | Gauge | `1` | CI workflow runs by repo, workflow, status and conclusion. |
| `devops_cli_project_items` | Gauge | `1` | Roadmap items, the issues with a priority label, by repo, release, state, type and priority. The repo is the casefolded owner/name of the repository. The release is the first v* tag whose commits close the item. A label is empty when the item has no value for it. |
| `devops_cli_project_release_interval_days` | Histogram | `d` | Days elapsed between consecutive project releases, by repo and release. |
| `devops_cli_project_traffic_views` | Gauge | `1` | GitHub repository total page views count, by repo. |
| `devops_cli_project_traffic_views_uniques` | Gauge | `1` | GitHub repository unique visitors count, by repo. |
| `devops_cli_project_traffic_clones` | Gauge | `1` | GitHub repository total git clones count, by repo. |
| `devops_cli_project_traffic_clones_uniques` | Gauge | `1` | GitHub repository unique cloners count, by repo. |
| `devops_cli_project_traffic_referrers` | Gauge | `1` | GitHub repository traffic referrals count by repo and referrer source. |
| `devops_cli_project_traffic_paths` | Gauge | `1` | GitHub repository traffic page views by repo and content path. |
| `devops_cli_project_stars` | Gauge | `1` | GitHub repository stargazers count, by repo. |
| `devops_cli_project_forks` | Gauge | `1` | GitHub repository forks count, by repo. |
| `devops_cli_upstream_service_status` | Gauge | `1` | Upstream cloud service operational status severity code (0=none/operational, 1=minor, 2=major, 3=critical) by service. |
| `devops_cli_upstream_component_status` | Gauge | `1` | Upstream cloud service component status code (0=operational, 1=degraded, 2=partial_outage, 3=major_outage) by service and component. |
| `devops_cli_research_open_findings` | Gauge | `1` | Open research findings, by severity: the advisories that affect a pin of the project. `devops research sweep` sets one value for each severity of the scale, with zero for a severity that has no finding. It sets none when a lookup got no answer. |
| `devops_cli_repos_drift_rows` | Gauge | `1` | Rows of the last drift check of a repository of service.repos, by repo and state: drift (pending, failed or waiting) or not_readable. `devops repos onboard --all --plan` sets both values of each repository, zero included, and counts no row that informs only. |
| `devops_cli_infra_drift_hosts` | Gauge | `1` | Hosts of an infra repo with drift in the last drift check, by repo. |
| `devops_cli_infra_runs_total` | Counter | `1` | Runs of devops infra that can change or check the hosts of an infra repo, by repo, command (apply, drift, node drain, node uncordon, node restart or node reboot) and result: ok, drift, refused, stopped or failed. |
| `devops_cli_store_pending_uploads` | Gauge | `1` | Number of uploads queued locally in store/pending.jsonl awaiting sync. |
| `devops_cli_dependencies_outdated` | Gauge | `1` | Outdated dependencies reported by Renovate, by repository and manager; at most 140 series across 7 repositories and 20 managers.. |
| `devops_cli_dependencies_tracked` | Gauge | `1` | Tracked dependencies reported by Renovate, by repository and manager; at most 140 series across 7 repositories and 20 managers.. |
| `devops_cli_dependencies_libyears` | Gauge | `1` | Total dependency lag in libyears reported by Renovate, by repository and manager; at most 140 series across 7 repositories and 20 managers.. |
| `devops_cli_dependency_update_oldest_pending_seconds` | Gauge | `s` | Age in seconds of the oldest pending dependency update per repository from Renovate, or 0 when none are pending; at most 7 series across 7 repositories.. |

No process sends local savings in USD. `devops_cli_ai_tokens_total{local="true"}`
counts the tokens that a local model ran for devops-cli. The AI spend dashboard takes
its local savings from the gateway's own token counters of the in-cluster Ollama
deployments, and multiplies them by its hidden constant
`reference_price_usd_per_token`, so a label that a client sets does not change them
(#5914). The constant holds the price of `ai.reference_model` and
`ai.reference_embedding_model` of the Service ConfigMap template, from its
`ai.price_overrides`, for each operation and token type. The same settings price the
local ledger that `devops ai cost` reports.

`devops_cli_ai_requests_total`, `devops_cli_ai_tokens_total`,
`devops_cli_ai_spend_usd_total` and `devops_cli_ai_model_answers_total` carry `row`:
the job row of the Service whose work sent the model request, as on
`devops_cli_github_requests_total`. In the Service, the rows intake, refine, retitle,
stage and alternatives send model requests. The runner Job of an item sends
implement. A request outside a row, such as one of a command line, sends other.
The scoped update of an `issues` webhook delivery sends intake, the row of its job.
A reply that names its model adds 1 to the answer count, one time: an agent that
`build_agent` makes, such as the run of a stage, refine or alternatives row, counts
each request, and an implement step counts the replies of its run. A chat call of
`LLMClient`, such as one of intake, adds no answer count. A series of the Service
splits into at most one series for each row that uses its model and other: 6 of
them. In the 7 days to 2026-11-11, roadmap-service sent 53 series of the four
(tokens 32, spend 8, requests 11, answers 2), so it sends at most 318 with the row.
A runner Job and a command line send one row, so their series count does not change.

---

## Distributed Tracing & W3C Context Propagation

- **Root Trace Context**: CLI delegate sets up root spans (`cli.<subcommand>`) with execution metadata.
- **No Argument Values**: The command spans describe the command line with the command (`cli.command`), its command path (`cli.command_path`, such as `devops config set`), the number of arguments (`cli.args_count`) and the names of the parameters (`cli.kwargs_keys`). They do not record the argument values. An argument can be a credential (`devops config set <key> <value>`), and a secret pattern does not find all credentials. For this reason, the command spans and the resource have no `process.command_line` and no `process.command_args`. The OpenTelemetry semantic conventions make these two attributes Opt-In, and give `process.command_line` to the full command line, not to the name of the command.
- **Subprocess Spans**: Each program that devops-cli runs gets a `subprocess.<program>` span with the name of the program (`process.executable.name`) and the number of its arguments (`process.args_count`). By default the span does not record the arguments, because a command such as `devops uv run` or `devops gh api` passes the arguments of a person on to the program. To record them for a debugging session, set `telemetry.capture_command_args` to `true` (`devops config set telemetry.capture_command_args true`). Then the span holds the arguments in `process.command_args`, each argument through the secret mask. The mask does not find all credentials, so set the option back to `false` after the session. A subprocess span never holds `process.command_line`.
- **Profile Span**: `devops telemetry profile` runs the command line that it gets under a `telemetry.profile` span. The span holds the command path of the profiled command (`cli.command_path`, such as `devops config set`) and the number of its other words (`cli.args_count`). It does not record the argument values, also when `telemetry.capture_command_args` is `true`. The profiled command runs as a program of devops-cli, so with that option on, its `subprocess.<program>` span under the profile span holds the arguments in `process.command_args`.
- **LLM Content Gating**: Native AI inference spans (`ai.llm.dispatch`) omit `llm.prompt_preview` and `llm.response_preview` by default. The pydantic-ai spans omit the text of prompts, replies, tool arguments and tool results by default. They keep the roles, the part types, the tool names and the tool definitions (`gen_ai.tool.definitions`). With the `--logfire` option of the review commands, Logfire makes the agent spans as a local SDK: it scrubs private host patterns, hands its spans to the same exporter as the own spans and sends nothing to Logfire's cloud. The option stops with an error while an `OTEL_EXPORTER_OTLP_*ENDPOINT` variable is set, because Logfire then adds its own OTLP exporter. To record the text for debugging, set `telemetry.capture_llm_content` to `true` (`devops config set telemetry.capture_llm_content true`).
- **Library Spans**: pydantic-ai, the MCP client and the LLM gateway client make their spans through the OpenTelemetry API. When a process builds its first pydantic-ai model and telemetry export is on, devops-cli sets an OpenTelemetry SDK tracer provider for these spans (`telemetry/library_spans.py`). Each agent run then makes an `invoke_agent <agent>` span, a `chat <model>` span for each model request, with the token use in `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens` and `gen_ai.usage.cache_read.input_tokens`, and an `execute_tool <tool>` span for each tool call. The MCP client makes its own spans, and the gateway client makes an HTTP client span for each request. The spans go in batches, as OTLP protobuf, through the same exporter as the own spans, so they take the egress-checked client and are not sent in a dry run. The own spans and the library spans share the OpenTelemetry context: an agent span nests under the span that was open when the agent ran, and an own span in a tool nests under the `execute_tool` span. Only the gateway client puts `traceparent` and `baggage` headers on its requests for these spans. The global propagator of the OpenTelemetry API injects nothing, so an MCP request carries no `traceparent` or `baggage` in its `_meta`, and an MCP server span starts its own trace. The process sets no `OTEL_EXPORTER_OTLP_ENDPOINT` for them and sends nothing to Logfire's cloud.
- **Usage Errors**: The message of a usage error quotes the arguments, such as `Got unexpected extra argument (<value>)` from the parser or a `typer.BadParameter` that a command raises. Thus the command spans record the class of the error (`error.type`) and the exit code (`cli.exit_code`), and not the message. The person sees the error box of Typer, and `devops_cli_command_total` counts the command with the status `error`.
- **Usage-Error Record**: The root group of the CLI records each usage error, also of a help query, a dry run and an MCP tool, and then Typer shows it as before. Click's error types give the kind, such as `unknown_command`, `unknown_option` or `missing_argument`. `devops_cli_usage_error_total` counts it by `kind`, `command_path` (the declared names below `devops`, such as `pr view`) and `caller`: `person`, `agent`, `ci` or `mcp`. The `detect_agent` library reads the agent markers, such as `AI_AGENT`, and the implement job sets `AI_AGENT=devops-implement`. The log record `cli_usage_error` and one JSON line of `usage-errors.jsonl` under the user data root also hold the typed command word or the option name, Click's suggestion, whether a usage hint matched (`hinted` / `usage.hinted`), the agent tool and the version. A word that is not in the form of a CLI name, such as a token, a number or a path, is recorded as `<value>`. No record holds the message, an argument value or the command line. The ledger keeps 1 MiB in each of 4 files, and `telemetry.usage_ledger` set to `false` stops it.
- **Reported Failures**: A command that prints its own error and exits with a non-zero code is counted one time in `devops_cli_command_total`, with the status `error`. Its command span records the exit code in `cli.exit_code`. devops-cli logs no record for that exit. The log export gets the records that the command logs and the record of an unhandled exception.
- **W3C `traceparent` Injection**: Subprocesses, sandbox containers (`devops sandbox deploy`, `devops docker sandbox`, `devops test sandbox`) and commands run with `devops sandbox exec` receive the active span as `TRACEPARENT` in their environment (and `TRACESTATE` when one is set). A container's parent is its `sandbox.deploy` or `docker.workload_sandbox.run` span, and each exec's is its own `sandbox.exec` span. With telemetry disabled, nothing is added.
- **OTLP Exporter**: Spans and metrics go to the OpenTelemetry Collector at `telemetry.endpoint` (`DEVOPS_CLI_TELEMETRY_ENDPOINT`). When devops-cli's configuration names none, OpenTelemetry's own `OTEL_EXPORTER_OTLP_ENDPOINT` names it, else `http://localhost:4318`. `telemetry.enabled` (`DEVOPS_CLI_TELEMETRY_ENABLED`) turns export off. When the configuration cannot load, those two variables alone decide, and export stays off unless `DEVOPS_CLI_TELEMETRY_ENABLED` turns it on.

---

## LLM Span Attributes

LLM spans follow the OpenTelemetry GenAI semantic conventions, which live in `open-telemetry/semantic-conventions-genai` and have no tagged release. `src/devops_cli/telemetry/semconv_genai.json` pins them to commit `b31e9e8ea26ac1c086d3313d474e31d7c3f391ae`, resolved with weaver 0.26.1, and lists their current attribute keys, metric names and span types.

- **Inference spans**: `ai.llm.dispatch` and `ai.llm.stream` are CLIENT spans of the `gen_ai.inference.client` type. Both carry `gen_ai.operation.name` (`chat`), `gen_ai.provider.name` (`anthropic` for the `claude` provider, other provider ids unchanged) and `gen_ai.request.model`, plus `server.address` and `server.port` when one backend host served the request. They come from the origin of the URL that the client called, so they never hold userinfo. When the URL has no port, `server.port` is the default port of the scheme. Only `ai.llm.dispatch` carries the reply's usage (`gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`) and `gen_ai.response.model`. `ai.llm.stream` carries `gen_ai.request.stream` and `gen_ai.response.time_to_first_chunk` in seconds. Both carry `gen_ai.response.finish_reasons` with the reason the provider gave for the reply's end (`stop`, `length`, `content_filter` or `tool_call`), and leave it out when the provider gave none.
- **Wrapper spans**: `ai.llm.chat` and `ai.client.chat_structured` are INTERNAL and set no operation, usage or response keys, so each request is counted once.
- **Gateway slot wait**: A chat call to the LLM gateway first waits in the process for one of the gateway's backend slots. The wait is an INTERNAL `ai.llm.gateway_slot` span under the call's `ai.llm.dispatch` or `ai.llm.stream` span, with `llm.gateway.slots` and `llm.gateway.slot_wait_seconds`, and an observation of `devops_cli_ai_gateway_slot_wait_seconds`. The call's `llm.wall_seconds`, its time to first chunk and its spend's duration start once it holds the slot, so the wait is not counted as inference.
- **Ollama slot wait**: A call to Ollama first waits in the process for a slot on one of its nodes, queued by priority: `high` first, `as_available` last. Each call observes its wait once in `devops_cli_ai_ollama_slot_wait_seconds`, by `priority` and by `outcome`: `ok` once it holds a slot, or `timeout` when its deadline passes with no slot. A call that finds a free slot observes about 0 s, so the quantiles cover every call.
- **Private keys**: Anything the conventions do not define is written under `llm.*`, such as `llm.request.priority`, `llm.tokens_per_second` and `llm.usage.cost_usd`, never under `gen_ai.*`.
- **Check**: `tests/telemetry/test_telemetry_semconv.py` reads every Python file under `src/devops_cli/`, comments and docstrings included. It fails on a quoted string starting with `gen_ai.` that is not a current attribute key or metric name in the snapshot, and on any f-string that builds one.
- **Refresh**: A person moves the pin with `devops telemetry semconv refresh --commit <sha>`, which needs weaver on PATH and network access, then fixes what the check reports. The devtools image `ghcr.io/dan-petty/devtools` has weaver in `/usr/local/bin`, and Renovate keeps its version current there. The gate never runs weaver.
