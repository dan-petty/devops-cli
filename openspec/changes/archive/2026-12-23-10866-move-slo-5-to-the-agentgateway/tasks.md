# Tasks

## 1. SLO 5

- [x] 1.1 Read the agentgateway series in the query cases and the review fact
  - Verification: `$ uv run pytest tests/prometheus/test_dashboard_queries.py tests/roadmap/project_review/test_review_catalog.py`
- [x] 1.2 Name the series in the SLO 5 row of `k8s/README.md`
  - Verification: `$ git grep -n "agentgateway_requests_total" k8s/README.md`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
