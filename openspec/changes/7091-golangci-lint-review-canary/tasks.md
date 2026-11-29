# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing tests for `golangci-lint` in `CONST_CANARY_TOOLS`, `materialize_canary_fixtures`, `build_canary_request`, `evaluate_canary_gate`, and Go review canary gating
  - Verification: `$ uv run devops ci test tests/security/test_review_canary.py tests/security/test_review_pipeline_go.py`
- [x] 1.2 Add `golangci-lint` canary constants, shared SARIF canary parsing, fixture materialization, request builder, `_ensure_tool_canaries` wiring, and recorded `2.15.0` SARIF fixture
  - Verification: `$ uv run devops ci test tests/security/test_review_canary.py tests/security/test_review_pipeline_go.py`

## 2. Checks

Kind: other.

- [x] 2.1 Verify OpenSpec, linting, formatting, types, and full CI checks pass
  - Verification: `$ uv run devops openspec check && uv run devops ci --check --only lint,format,typecheck,constructs,swallowed-failures,deps,docs`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
