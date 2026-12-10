# Tasks

## 1. A trace for each row and each refine item

Kind: behavior. Changes: `tests/roadmap/test_roadmap_run_job_rows.py`, `tests/roadmap/refine/test_roadmap_refine_round.py`, `src/devops_cli/telemetry/tracer.py`, `src/devops_cli/roadmap/work_span.py`, `src/devops_cli/roadmap/run.py`, `src/devops_cli/roadmap/refine/refine.py`.

- [x] 1.1 Tests fail first: each `service.row` span of a round with two rows is the root of its own trace with one link to the round span, and the round trace holds no row and no child process span. Each item of the refine row is the root of its own trace with one link to the row span. An item whose write fails ends its span with an error, and a refine of the command line starts no item span.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_job_rows.py tests/roadmap/refine/test_roadmap_refine_round.py`
- [x] 1.2 `trace_span` and `OTelTelemetryClient.span` take `new_trace`. `work_span` runs a row or an item in such a span. `_row_span` and the refine item loop use it. `plan_refine` takes `item_traces`, which only `_run_refine_adapter` gives, and `RefineWriter.settle` returns the class of the error of a write that failed.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_job_rows.py tests/roadmap/refine/test_roadmap_refine_round.py tests/telemetry/test_library_spans.py`

## 2. One name for each value

Kind: behavior. Changes: `tests/telemetry/test_telemetry.py`, `tests/core/test_telemetry_deduplication.py`, `src/devops_cli/telemetry/tracer.py`, `src/devops_cli/core/process.py`, `src/devops_cli/server/app.py`, `src/devops_cli/security/vulnerability_lookup.py`.

- [x] 2.1 Tests fail first: a span of `trace_span` holds no key that the Resource holds with the same value and no legacy name, and a `subprocess.<bin>` span holds no `subprocess.*` copy of a `process.*` value.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry.py tests/core/test_telemetry_deduplication.py`
- [x] 2.2 `_enrich_span_attributes` adds no Resource value and no legacy name, `_normalize_and_deduplicate_attributes` moves each legacy name to its semantic convention name, and `run_subprocess` writes only the `process.*` names. Delete `_ALIAS_FALLBACKS` and `_sync_attribute_aliases`. The Service HTTP span and the threat lookups write only `http.response.status_code`.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry.py tests/core/test_telemetry_deduplication.py tests/core/test_process.py`

## 3. Documents

Kind: documents. Changes: `docs/TELEMETRY.md` (through `src/devops_cli/docs/generator.py` and `devops docs generate`), `docs/CLUSTER.md`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/telemetry_and_observability.md`, `src/devops_cli/ai/knowledge_base/it_domains/tools/opentelemetry_jaeger.md`, `src/devops_cli/ai/knowledge_base/it_domains/topics/observability_and_distributed_tracing.md`, `openspec/specs/roadmap-service-spans/spec.md`.

- [x] 3.1 `docs/TELEMETRY.md` names the Resource values and the row and item traces. The knowledge base names `process.executable.name` in place of `subprocess.bin`, and the purpose of `roadmap-service-spans` names root spans with links.
  - Verification: `$ ! git grep -n "subprocess\.bin" src/devops_cli/ai/knowledge_base docs`

## Workflow follow-up

- The drop alert and the `llm-gateway` span check: dan-petty/homelab#1229.
- Pending an agent: the Tempo search `{ resource.service.name = "roadmap-service" && name =~ "service.job .*" } > { name =~ "service.row .*" }` over the last 1 h, with the limit 50, returns 0 traces. Run it 24 h after the release is live on roadmap-service. The review agent posts the count in one comment on #9266.
- Pending an agent: `uv run devops prometheus query 'sum(increase(tempo_discarded_spans_total{reason=~"trace_too_large.*"}[24h])) / sum(increase(tempo_distributor_spans_received_total[24h]))'` prints a value below 0.10. Run it 24 h after this release and #9195 are both live. For the same 24 h, read each trace that a `TRACE_TOO_LARGE` line of the Tempo log names with `GET /api/traces/<id>`: no trace that Tempo returns holds a `roadmap-service` span. The review agent posts both results in one comment on #9266.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
