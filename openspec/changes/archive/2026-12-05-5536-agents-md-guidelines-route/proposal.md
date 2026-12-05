# Proposal: 5536-agents-md-guidelines-route

## Why

Managed repositories do not hold local copies of `docs/guidelines/`, so generated `AGENTS.md` files never route agents to shared SRE, Kubernetes, production readiness, or agentic job guidelines (#5536).

## What changes

- Add `CONST_DOCS_SITE_URL` (`https://dan-petty.github.io/devops-cli/`) and `CONST_GUIDELINES_INDEX` (`docs/guidelines/index.md`) in `src/devops_cli/config/constants.py`.
- Record `guidelines_link` on `ProjectMetadata` in `parse_project_metadata`, choosing `docs/guidelines/index.md` locally when present or `<CONST_DOCS_SITE_URL>docs/guidelines/` otherwise, and render the fixed `apply a shared guideline` row in `src/devops_cli/templates/AGENTS.md.j2`.
- Verify `site_url == CONST_DOCS_SITE_URL` in `verify_pages_configuration` (`src/devops_cli/github/pages.py`) when `docs/guidelines/index.md` exists.
- Document the row and constant in `src/devops_cli/ai/knowledge_base/devops_cli/tasks/agent_instructions_scaffolding.md` and update `tests/invariants/test_agents_md.py`.

## Impact

- `src/devops_cli/config/constants.py`
- `src/devops_cli/ai/instruction_generator.py`
- `src/devops_cli/templates/AGENTS.md.j2`
- `src/devops_cli/github/pages.py`
- `src/devops_cli/ai/knowledge_base/devops_cli/tasks/agent_instructions_scaffolding.md`
- `tests/invariants/test_agents_md.py`, `tests/ai/test_agents_md_guidelines_route.py`
