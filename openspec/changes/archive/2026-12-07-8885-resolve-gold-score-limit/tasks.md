# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/roadmap/test_roadmap_resolve_answer.py` and `tests/roadmap/test_roadmap_resolve.py` for packaged gold-score fallback, missing score at both paths, failing packaged score of 51/58, and `roadmap.resolve.limit` default
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/test_roadmap_resolve_answer.py tests/roadmap/test_roadmap_resolve.py -q`
- [x] 1.2 Ship `src/devops_cli/roadmap/gold_score.json` from `devops roadmap eval resolve`, update `live_run_problem` in `src/devops_cli/roadmap/resolve_measure.py`, and read `roadmap.resolve.limit` in `src/devops_cli/commands/roadmap_jobs.py`
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/test_roadmap_resolve_answer.py tests/roadmap/test_roadmap_resolve.py tests/roadmap/test_roadmap_resolve_eval.py tests/commands/test_roadmap_eval_resolve.py -q`

## 2. Manifest and Docs

- [x] 2.1 Remove `--limit 5` from `k8s/devops/workflowtemplate-roadmap-resolve.yaml`, update `HELP.roadmap.resolve` and `HELP.roadmap.resolve_limit` in `src/devops_cli/lang/en/help.py`, and regenerate `docs/commands/roadmap.md`
  - Verification: `argo lint --offline k8s/devops/workflowtemplate-roadmap-resolve.yaml && UV_COMPILE_BYTECODE=0 uv run devops docs generate && git diff --exit-code docs/commands/roadmap.md`
