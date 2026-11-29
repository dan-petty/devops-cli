# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for the decision-model KB page, README index, `pydantic_ai.md` link, and `ask-jev` skill rules and situation levels.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest --no-cov tests/ai/test_kb.py tests/invariants/test_skills.py -k "decision_models_page or score_levels or ask_jev_skill_links" -q`
- [x] 1.2 Add `decision_models.md`, list it in `src/devops_cli/ai/knowledge_base/README.md`, link it in `pydantic_ai.md`, and update all three `ask-jev/SKILL.md` copies.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest --no-cov tests/ai/test_kb.py tests/invariants/test_skills.py tests/invariants/test_adr_superseded_citations.py -q`

## 2. Documents

- [x] 2.1 Regenerate `docs/KNOWLEDGE_BASE.md` with `uv run devops docs generate` and verify `uv run devops ci --only docs,lint,format,typecheck,security,test-tree`.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only docs,lint,format,typecheck,security,test-tree`
