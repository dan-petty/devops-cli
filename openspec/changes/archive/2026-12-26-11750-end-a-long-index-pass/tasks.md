# Tasks

## 1. The end of a pass (behavior)

- [x] 1.1 Write `tests/ai/rag/test_rag_ingest_deadline.py`, and see it fail
  - Verification: `$ uv run pytest -q -n 0 tests/ai/rag/test_rag_ingest_deadline.py`
- [x] 1.2 Add `pass_end`, give the index run its `stop_at`, and count the result `deadline`
  - Verification: `$ uv run pytest -q -n 2 tests/ai/rag/test_rag_ingest_deadline.py tests/ai/rag/test_rag_ingest.py tests/ai/rag/test_indexing_failure_and_resume.py`

- [x] 1.3 Write the rule test of a repository that stays late, see it fail, and read the success over one day
  - Verification: `$ uv run pytest -q -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts_every_alert_rule`

## 2. The documents (documents)

- [x] 2.1 Name the end of a pass in `k8s/README.md` and `docs/cheatsheets/ai_and_rag.md`, and generate `docs/TELEMETRY.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the first release with a new chunker version runs in the cluster, read `devops_cli_rag_ingest_runs_total{result="deadline"}` and the phase of the `rag-ingest` Workflows of that day, and post both on #11750.
