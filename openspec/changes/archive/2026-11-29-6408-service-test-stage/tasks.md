# Tasks

## 1. Behavior

- [x] 1.1 Add contract tests in `tests/invariants/test_service_image.py` for Dockerfile stage digest pinning and `service-test` stage base allowance
  - Verification: `pytest tests/invariants/test_service_image.py`
- [x] 1.2 Add `service-test` stage to `Dockerfile` and update `.github/workflows/service-image-test.yml` and `tests/ci/test_fail_to_pass.py`
  - Verification: `pytest tests/invariants/test_service_image.py tests/invariants/test_workflow_contracts.py tests/ci/test_fail_to_pass.py`

## 2. Documents

- [x] 2.1 Update `docs/SDLC.md` and run `devops ci` static/workflow/docs/openspec gates
  - Verification: `uv run --no-sync devops ci --only lint,format,typecheck,docs,openspec,constructs,test-tree,startup-imports,actionlint,zizmor`
