# Proposal: #4776

## Why
Every commit runs `ast-grep-scan` over all of `src` and `tests` and `ast-grep-test` even when rules did not change, `ruff-pre-commit` pins Ruff separately from `uv.lock`, and `devops-ci-pre-push` runs only `lint,format,domain`, missing `constructs`, `swallowed-failures`, `deps`, and `uv-check` before push (#4776).

## What Changes
- Scope `ast-grep-scan` in `.pre-commit-config.yaml` to staged Python files under `src/` and `tests/` via `uv run --no-sync` and scope `ast-grep-test` to `.ast-grep/` and `sgconfig.yml`.
- Replace `ruff-pre-commit` with local `ruff-check` and `ruff-format` hooks using `uv run --no-sync ruff` so `uv.lock` is the single Ruff pin.
- Upgrade `.pre-commit-config.yaml` local hooks to `language: unsupported`, set `minimum_pre_commit_version: 4.4.0`, remove redundant `stages: [pre-commit]`, keep `pre-commit-hooks` at `v6.0.0`, keep `branch-current` first, bound `openspec-gate` with `timeout 90` (keeping plain `uv run`), and expand `devops-ci-pre-push` to `lint,format,constructs,swallowed-failures,deps,uv-check,domain` under `timeout 40`.
- Update `tests/gate/construct_gate.py` so `_pre_commit_scan_cmd_escapes` verifies the `--no-sync` staged scan hook command while `constructs` CI keeps full-tree `CONST_AST_GREP_SCAN_ARGS`.
- Remove `"constructs"` from `CONST_ROADMAP_IMPLEMENT_SCOPED_ROWS` (`src/devops_cli/config/constants.py`) because the pre-push stage of the runner Job now runs it once per push.
- Update `src/devops_cli/roadmap/runner_tools.py`, tests, `CONTRIBUTING.md`, `docs/adr/0014-*`, `docs/SDLC.md`, `docs/CLUSTER.md`, `docs/ROADMAP_WORKFLOW.md`, and `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ci_quality_gate.md`.

## Capabilities

### Modified Capabilities
- `ci-gate-rows`: staged `ast-grep-scan`, rule-gated `ast-grep-test`, local `uv run --no-sync ruff` hooks, `timeout 90` on `openspec-gate`, `language: unsupported` with `minimum_pre_commit_version: 4.4.0`, and expanded 7-row `devops-ci-pre-push` within the 94 s pre-push budget.
- `roadmap-implement-runner`: `CONST_ROADMAP_IMPLEMENT_SCOPED_ROWS` omits `constructs` because `pre-push` already runs it.

## Impact
- `.pre-commit-config.yaml`
- `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/runner_tools.py`
- `tests/gate/construct_gate.py`, `tests/invariants/test_construct_gate_check.py`, `tests/invariants/test_workflow_contracts.py`, `tests/roadmap/implement/test_roadmap_implement_scoped_ci.py`, `tests/roadmap/implement/test_roadmap_implement_job_scoped.py`, `tests/roadmap/implement/test_roadmap_implement_project_steps.py`, `tests/telemetry/test_roadmap_intake_implement_metrics.py`
- `CONTRIBUTING.md`, `docs/adr/0014-required-checks-gate-the-merge-and-the-pre-push-hook-runs-the-fast-static-checks.md`, `docs/SDLC.md`, `docs/CLUSTER.md`, `docs/ROADMAP_WORKFLOW.md`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ci_quality_gate.md`

## Feasibility
Confirmed against `.pre-commit-config.yaml`, `uv run pre-commit --version` (`pre-commit 4.7.0` >= `4.4.0`), `src/devops_cli/config/constants.py:4078`, `tests/gate/construct_gate.py:372-403`, and `tests/invariants/test_workflow_contracts.py:218-239`. Fits in one pull request.

## Existing Tool Considered
Pre-commit (`pre-commit` 4.7.0, MIT) and coreutils `timeout` already drive all hooks and enforce per-hook time limits. `ruff` and `ast-grep` are invoked from the locked environment (`uv run --no-sync`) instead of duplicating pins or re-implementing checks. No custom hook runner is built. Deletes the external `ruff-pre-commit` hook repo entry and `"constructs"` from `CONST_ROADMAP_IMPLEMENT_SCOPED_ROWS`.
