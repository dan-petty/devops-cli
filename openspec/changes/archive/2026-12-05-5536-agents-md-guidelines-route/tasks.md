# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for `CONST_DOCS_SITE_URL`, `CONST_GUIDELINES_INDEX`, shared guideline routing row, guideline stability, and `verify_pages_configuration` site URL check
  - Verification: `$ uv run pytest -n 0 tests/ai/test_agents_md_guidelines_route.py`
- [x] 1.2 Add constants, metadata/template routing row, `pages.py` site URL verification, and update `tests/invariants/test_agents_md.py`
  - Verification: `$ uv run pytest -n 0 tests/ai/test_agents_md_guidelines_route.py tests/invariants/test_agents_md.py tests/github/`

## 2. Documents

- [x] 2.1 Update `agent_instructions_scaffolding.md` and pass `make lint` and `uv run devops gh pages verify`
  - Verification: `$ uv run devops gh pages verify && make lint`
