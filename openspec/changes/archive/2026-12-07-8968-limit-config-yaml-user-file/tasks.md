# Tasks

## 1. Behavior

- [x] 1.1 Write failing `owner_class_of` and `post_check` tests for committed vs user `config.yaml`
  - Verification: `UV_COMPILE_BYTECODE=0 uv run devops test fail-to-pass --base origin/main`
- [x] 1.2 Scope the `config edits` pattern in `src/devops_cli/roadmap/resolve.py`
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/test_roadmap_resolve.py tests/roadmap/test_roadmap_resolve_answer.py -q`

## 2. Documents

- [x] 2.1 Clarify user `config.yaml` wording across prompts, `AGENTS.md`, `CONTRIBUTING.md`, `SECURITY.md`, `CONTEXT.md`, and specs
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest tests/invariants/test_agents_md.py tests/roadmap/refine/test_roadmap_refine_proposal.py -q`
