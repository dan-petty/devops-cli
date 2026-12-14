# Design

## Decisions

- Set `DEVOPS_CLI_PROMETHEUS_URL` directly on `due-review` and `version-review` in `k8s/devops/workflowtemplate-project-review.yaml` rather than globally in `configmap.yaml`, matching `mcp-server` and `cronjob-openrouter-reconcile` so only pods whose NetworkPolicy admits `monitoring:9090` receive the Prometheus endpoint.
- Use `_first_monday_at_or_after(scan_bound)` in `_due_weeks_for_repo`: existing index entries start on Monday 00:00 UTC so backfill from an older index entry is unchanged, while an empty or recent index starts on the first Monday at or after `now - lookback_days` so every selected week stays inside 30-day telemetry retention.
- Guard `generate_review_narrative()` in `run_review()` with `_ai_narrative_configured(settings)` so gateway (`gateway_url`), explicit Ollama (`api_base_url`), or cloud providers (`api_base_url` or `get_ai_api_key`) trigger narrative generation, while default unconfigured `ollama` settings in tests make zero network calls.

## Rejected alternatives

- Putting `prometheus.url` in shared `configmap.yaml`: rejected because pods without `monitoring:9090` egress should not attempt Prometheus queries.
- Running `generate_review_narrative()` unconditionally in `run_review()`: rejected because default unconfigured `Settings()` defaults to `provider="ollama"` and would attempt connections to `127.0.0.1:11434` during offline tests.
