# Tasks

## 1. Hook Configuration, Construct Gate, and Scoped CI Contract
Kind: behavior

- [x] 1.1 Add failing contract assertions for the updated `.pre-commit-config.yaml` hooks, `tests/gate/construct_gate.py`, and `CONST_ROADMAP_IMPLEMENT_SCOPED_ROWS`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest -q tests/invariants/test_workflow_contracts.py tests/invariants/test_construct_gate_check.py tests/roadmap/implement/test_roadmap_implement_scoped_ci.py`
- [x] 1.2 Update `.pre-commit-config.yaml`, `tests/gate/construct_gate.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/runner_tools.py`, and affected scoped-CI test fixtures
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest -q tests/invariants/test_workflow_contracts.py tests/invariants/test_construct_gate_check.py tests/commands/test_ruff_complexity_cap.py tests/commands/test_net_construct_rules.py tests/roadmap/test_roadmap_runner_tools.py tests/roadmap/implement/test_roadmap_implement_scoped_ci.py tests/roadmap/implement/test_roadmap_implement_job_scoped.py tests/roadmap/implement/test_roadmap_implement_project_steps.py tests/telemetry/test_roadmap_intake_implement_metrics.py`

## 2. Hook Smoke Verification
Kind: other

- [x] 2.1 Validate `.pre-commit-config.yaml` and verify commit and pre-push hook behavior with `pre-commit validate-config` and `pre-commit run`
  - Verification: `$ uv run pre-commit validate-config && uv run pre-commit run ast-grep-test --files src/devops_cli/config/constants.py`

## 3. Documents and CI Gates
Kind: other

- [x] 3.1 Update `CONTRIBUTING.md`, ADR 0014, `docs/SDLC.md`, `docs/CLUSTER.md`, `docs/ROADMAP_WORKFLOW.md`, and `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ci_quality_gate.md`, then run local static gates
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,docs,openspec,constructs`

Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
