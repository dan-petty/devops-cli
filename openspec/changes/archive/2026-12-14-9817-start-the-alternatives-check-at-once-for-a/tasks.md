# Tasks

## 1. Behavior

- [x] 1.1 Order the first pass by priority and recheck nothing while an item has no check.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_roadmap_alternatives.py -k "unchecked or stale or priority"`
- [x] 1.2 Set `first_pass_limit` 3, `backlog_interval_minutes` 20 and `backlog_threshold` 1 for the alternatives row in the ConfigMap and in the sandbox ConfigMap.
  - Verification: `$ git diff origin/main -- k8s/devops/configmap.yaml`
- [x] 1.3 Take every P0 item first in a refine round.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_selection.py`
- [x] 1.4 Count P1 items as an urgent placement, add the internal keys to the batch keys, and wake the alternatives lane after the settle time.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/intake/test_roadmap_intake_urgent_placement.py tests/roadmap/test_roadmap_run_webhook_keys.py tests/server/test_server_service.py`
- [x] 1.5 Run the fast lane for a round with the key of a placement.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_roadmap_alternatives_urgent.py`
- [x] 1.6 Make refine due after the check of a P0 or a P1 item.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_roadmap_run_urgent_chain.py`
- [x] 1.7 Count only the unchecked items that a round can take as the queue of the alternatives row, so an item in the retry delay holds no 20 minute cadence.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_roadmap_run_row_cadence.py`

## 2. Documents

- [x] 2.1 Fix `docs/CLUSTER.md`, `docs/roadmap/alternatives.md`, `docs/roadmap/jobs.md`, `docs/roadmap/refine.md`, the docstring of `run.py` and the help text of `devops roadmap run`.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
- [x] 2.2 Write the spec deltas.
  - Verification: `$ uv run devops openspec validate --all --strict`
