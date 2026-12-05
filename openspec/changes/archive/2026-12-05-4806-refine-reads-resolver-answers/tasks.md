# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/roadmap/refine/test_roadmap_refine_resolve.py` covering `resolved` request key, `resolve.answers_hash` selection, answered-hash skip, `P_STEP` criterion, `OWNER` frame linking, verified-quote `(owner decision)` vs `(proposed, by the rule of #N)`, and Ready from resolve answers alone
  - Verification: `$ uv run pytest -n 0 tests/roadmap/refine/test_roadmap_refine_resolve.py`
- [x] 1.2 Add `RefineRecordKey.RESOLVE_ANSWERS_HASH`, `src/devops_cli/roadmap/refine/refine_resolve.py`, wire selection, request building, owner-answer lookup, proposal validation, and section rendering in `src/devops_cli/roadmap/refine/refine.py`, and update `src/devops_cli/ai/tasks/roadmap_refine_proposal.md`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/refine/`

## 2. Documents and Quality Gate

- [x] 2.1 Validate OpenSpec changes and run full lint/type checks
  - Verification: `$ uv run devops openspec archive 4806-refine-reads-resolver-answers && make lint`
