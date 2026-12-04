# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for static-only `merge_candidate`, `--auto` merge workflow, required PR job contract, and ADR 0050 supersession
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci test tests/release/test_release_merge_guards.py tests/release/test_release_merge_pick.py tests/invariants/test_workflow_contracts.py`
- [x] 1.2 Remove check/mergeability guards in `merge_candidate.py`, update `release-merge.yml`, and add `test_workflow_contracts.py` invariant
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci test tests/release/test_release_merge_guards.py tests/release/test_release_merge_pick.py tests/invariants/test_workflow_contracts.py && UV_COMPILE_BYTECODE=0 uv run devops ci fail-to-pass --base origin/main`

## 2. Decision Record and Documents

- [x] 2.1 Add ADR 0050 superseding ADR 0013, move citations (`publish.yml`, `resolve.py`, `RELEASE_CYCLE.md`), regenerate ADR index, and run actionlint/zizmor/ADR checks
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci test tests/invariants/test_adr_records.py tests/invariants/test_adr_superseded_citations.py tests/roadmap/test_roadmap_adr.py tests/roadmap/test_roadmap_alternatives.py tests/roadmap/test_roadmap_resolve.py && UV_COMPILE_BYTECODE=0 uv run devops docs check`
