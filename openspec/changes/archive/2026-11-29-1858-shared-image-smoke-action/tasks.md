# Tasks

## 1. Behavior

- [x] 1.1 Write failing workflow contract tests in `tests/invariants/test_workflow_contracts.py` requiring `.github/actions/image-smoke/action.yml` with cases for `service`, `runner`, `mcp-server`, and `uv-seed` and requiring `ci.yml` and `release-image.yml` to call it
  - Verification: `$ .venv/bin/pytest -q tests/invariants/test_workflow_contracts.py`
- [x] 1.2 Create `.github/actions/image-smoke/action.yml` and wire `.github/workflows/ci.yml` and `.github/workflows/release-image.yml` to call it
  - Verification: `$ .venv/bin/pytest -q tests/invariants/test_workflow_contracts.py tests/invariants/test_architectural_invariants.py`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md` and `RELEASE_CYCLE.md` to name `.github/actions/image-smoke`, then run static workflow, actionlint, zizmor, and docs checks
  - Verification: `$ DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,docs,openspec,workflow,actionlint,zizmor,test-tree`
