# Tasks

## 1. Behavior

- [x] 1.1 Add the Alerting row for `RoadmapServiceWebhookEventMissing` to `k8s/README.md`
  - Verification: `$ uv run pytest -n 0 -q tests/prometheus/test_k8s_monitoring_alerting.py tests/commands/k8s/test_k8s_check.py`
- [x] 1.2 Cite ADR 0059 in `tests/commands/k8s/test_k8s_rag_ingest_manifests.py`
  - Verification: `$ uv run pytest -n 0 -q tests/invariants/test_adr_superseded_citations.py`

## 2. Documents

- [x] 2.1 Archive the change and verify the documents
  - Verification: `$ uv run devops docs check`
