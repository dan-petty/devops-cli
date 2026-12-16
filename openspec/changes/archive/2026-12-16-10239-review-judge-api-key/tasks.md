# Tasks

## 1. The judge sends the key

Kind: behavior. Reads: `src/devops_cli/roadmap/steps/review_judge.py`, `src/devops_cli/roadmap/consolidate_judge.py`, `src/devops_cli/ai/client/factory.py`. Changes: `src/devops_cli/roadmap/steps/review_judge.py`, `tests/roadmap/steps/test_roadmap_step_review_judge.py`.

- [x] 1.1 Write the failing test: a judge built with no client passes the key of `DEVOPS_CLI_AI_API_KEY` to the client factory.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/steps/test_roadmap_step_review_judge.py`
- [x] 1.2 Resolve the key with `get_ai_api_key(settings)` in `GatewayReviewJudge` and pass it as `api_key`.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/steps/test_roadmap_step_review_judge.py tests/roadmap/test_roadmap_review_row.py`

## 2. Documents

Kind: other. Reads: `docs/roadmap/jobs.md`. Changes: none expected.

- [x] 2.1 Check that no document names the missing key of the review judge, and that the generated pages are current.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, read the next `review-*` pod, `kubectl -n devops logs <pod> -c agent` and `-c publish`. The `agent` container must end `"result": "ok"` and the `publish` log must hold `source=model`. The earliest start is the first review pod that runs a version with this change.
