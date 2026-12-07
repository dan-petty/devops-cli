# Tasks

## 1. Behavior

- [x] 1.1 Verify `_collect_adr_index` in `src/devops_cli/roadmap/refine/refine.py` and `openspec/specs/roadmap-refine/context/spec.md` match the ADR-in-force index behavior.
  - Verification: `$ rg -n "_collect_adr_index" src/devops_cli/roadmap/refine/refine.py`

## 2. Documents

- [x] 2.1 Replace the stale sentence at `docs/roadmap/refine.md:9` and validate documentation checks.
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check && uv run pre-commit run --files docs/roadmap/refine.md`
