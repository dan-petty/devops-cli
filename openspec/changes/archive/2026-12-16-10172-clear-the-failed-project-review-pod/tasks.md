# Tasks

## 1. Check that the change of #10054 covers the pod of #10172

Kind: other. Reads: `openspec/changes/archive/2026-12-16-10054-project-review-alertmanager-egress/proposal.md`. Changes: none.

- [x] 1.1 Run the test that fails on `origin/main` with the `httpx2.ConnectError` of the pod of #10172, and passes with the change of #10054.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/project_review/test_review_sre.py -k does_not_answer`

## Workflow follow-up

- Pending an agent: at the earliest 3 hours after the Argo CD sync of Application `devops` with the change of #10054, and at the latest 7 days after that sync, run `devops prometheus query 'ALERTS{alertname="KubePodPhaseFailed",namespace="devops",alertstate="firing"}'`. It must return no series for a pod whose name starts with `project-review-`. The review agent posts the result in one comment on #10172.
