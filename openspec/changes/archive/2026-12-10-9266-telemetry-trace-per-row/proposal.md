# Proposal: #9266

## Why

Issue #9266. Tempo drops the new spans of a trace when the trace is larger than 1,000,000 bytes (`max_bytes_per_trace` of dan-petty/homelab). A Service round put each row, each child process and each model request of the round into one trace. The root span `service.job <repo>` ends last, so it arrives after the trace is full, and Tempo drops it. On 2026-12-09, Tempo dropped 47.6 % of the spans that it received in 24 h. Each span also held values that the Resource already holds (`process.pid`, `vcs.ref.name`, `vcs.revision_id`, `k8s.cluster.name`), and four values under two names (`vcs.branch`, `vcs.commit`, `k8s.context`, `k8s.namespace`). Each `subprocess.<bin>` span held four values under two names.

## What Changes

- `trace_span` and `OTelTelemetryClient.span` get the option `new_trace`. With it, the span is the root of a new trace, and it holds one link to the span that is active.
- The new module `src/devops_cli/roadmap/work_span.py` runs one unit of Service work in such a span. `_row_span` uses it for each row, and the refine row uses it for each item (`service.item refine`, with `service.repo`, `service.row` and `service.item`). Thus the trace of a round holds no row, and the trace of the refine row holds no item. A refine of the command line starts no item span.
- A span holds no value that the Resource holds. A span holds one name for each value, the semantic convention name. `_normalize_and_deduplicate_attributes` moves each legacy name to its semantic convention name and removes the legacy name. The tracer normalizes the attributes of the caller before it adds its own, so a value of the caller stays. The tracer cannot remove a name from a span that started, so a caller of `set_attribute` gives the semantic convention name: the Service HTTP span and the threat lookups no longer write `http.status_code`. `cli.error` stays beside `error.message` for #9281, and #9324 removes it.
- A `subprocess.<bin>` span holds `process.executable.name`, `process.args_count`, `process.working_directory` and `process.exit.code`, and no `subprocess.bin`, `subprocess.args_count`, `subprocess.cwd` or `subprocess.exit_code`.
- The knowledge base names `process.executable.name` in place of `subprocess.bin`.
- The trace shape and the span attributes are observable, so the change carries deltas for `command-telemetry`, `roadmap-service-spans` and `subprocess-spans`.
- This change fits one pull request. The same pull request delivers #9281 and #9282, because the three items change the same files.

## Acceptance criteria

- A test in `tests/roadmap/test_roadmap_run_job_rows.py` runs a round with two rows and an in-memory span exporter. It proves that each `service.row` span is the root of its own trace and holds one link to the `service.job` span of the round. It also proves that the round trace holds no `service.row` span and no `subprocess.*` span.
- A test proves that the refine row starts one trace for each item, and that each item root span holds a link to its row span.
- A test in `tests/telemetry/test_telemetry.py` proves that a span from `trace_span` holds no key that the Resource holds with the same value (for example `process.pid` and `k8s.cluster.name`). It also proves one name for each value: no `vcs.branch`, `vcs.commit`, `k8s.context` or `k8s.namespace` beside its semantic convention name.
- A test in `tests/telemetry/test_telemetry.py` proves that a `subprocess.*` span holds no `subprocess.bin`, `subprocess.args_count`, `subprocess.cwd` or `subprocess.exit_code` beside the `process.*` attribute of the same value.
- `openspec/specs/command-telemetry/spec.md` names one attribute for each value, and `openspec validate --all --strict` passes.
- A dan-petty/homelab issue for the drop alert and the `llm-gateway` span check exists, and this issue links it.
- 24 h after the release is live, the Tempo search `{ resource.service.name = "roadmap-service" && name =~ "service.job .*" } > { name =~ "service.row .*" }` over the last 1 h, with `limit=50`, returns 0 traces.
- 24 h after this release and #9195 are both live, `GET /api/traces/<id>` reads each trace that a `TRACE_TOO_LARGE` line of that 24 h names. No trace that Tempo returns holds a `roadmap-service` span (109 of 123 on 2026-12-09).
- 24 h after this release and #9195 are both live, `sum(increase(tempo_discarded_spans_total{reason=~"trace_too_large.*"}[24h])) / sum(increase(tempo_distributor_spans_received_total[24h]))` is below 0.10 (0.476 on 2026-12-09). The remainder holds the Renovate traces, which this issue does not cover.

## Capabilities

- Modified: `command-telemetry` (the `vcs.*` requirement; a new requirement for the Resource values and one name for each value).
- Modified: `roadmap-service-spans` (the row span is a root span with a link; the item span is the parent of the model requests of a refine item; a new requirement for the refine items).
- Modified: `subprocess-spans` (a new requirement for one name for each value).

## Impact

- A person who reads a round in Grafana follows the span link from a `service.row` span to its round, and from a `service.item refine` span to its row.
- The Tempo span metrics key on the service name and the span name, so the RED panels do not change. The new span name `service.item refine` adds one series.
- A TraceQL search on `span.vcs.branch`, `span.vcs.commit`, `span.k8s.context`, `span.subprocess.bin` or `span.subprocess.exit_code` finds nothing after the release. No dashboard, rule or document of either repository reads these names (`git grep` in both repositories).
- `resource.vcs.ref.name`, `resource.vcs.revision_id`, `resource.k8s.cluster.name` and `resource.process.pid` hold the values that the spans held.

## Feasibility

- At `origin/main` 8c312e6b2: `src/devops_cli/server/service.py` opens `service.job <repo>`, `_row_span` in `src/devops_cli/roadmap/run.py` opened each row as a child of it, and `run_subprocess` in `src/devops_cli/core/process.py` opens `subprocess.<bin>` for each child. `_enrich_span_attributes` wrote the pairs of names on each span.
- The OpenTelemetry SDK starts a new trace id when the parent context holds no span: `start_as_current_span(..., context=Context())` gives a span with no parent. The test of task 1.1 proves this with the `FakeCollector`.
- Live, from the triage of 2026-12-10: the 24 h drop ratio was 0.445. The live image held the same code.
- The companion issue dan-petty/homelab#1229 holds the drop alert and the `llm-gateway` span check. The section "Moved to new items" of #9266 links it.

## Existing Tool Considered

The OpenTelemetry Python SDK, which devops-cli already uses: a span link (`opentelemetry.trace.Link`) joins a new trace to the span of the round, an empty `opentelemetry.context.Context` starts the new trace, and the Resource holds the values of the process once. No new library is necessary. The change deletes `_ALIAS_FALLBACKS`, `_sync_attribute_aliases`, the alias writes of `_enrich_span_attributes` and `_detect_vcs_metadata`, and the `subprocess.*` copies of `_subprocess_span_attributes` and `_record_outcome`.
