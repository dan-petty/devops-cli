# Tasks

## 1. Behavior

- [x] 1.1 Write failing TDD tests in `tests/roadmap/test_brain_service.py` and `tests/commands/test_brain_commands.py` covering digest-first ordering, RAG `docs` citations, exclusion of `prompt` class and `openspec/changes/`, temporary git checkout `git grep` fallback with Qdrant/Valkey down, unavailable state with no checkout, and `--dry-run` request plan
  - Verification: `$ uv run pytest tests/roadmap/test_brain_service.py tests/commands/test_brain_commands.py`
- [x] 1.2 Implement four-source merge (`digest`, `docs`, `index`, `checkout`) in `src/devops_cli/roadmap/brain_service.py` and update plain-text rendering and `--dry-run` details in `src/devops_cli/commands/brain.py`
  - Verification: `$ uv run pytest tests/roadmap/test_brain_service.py tests/commands/test_brain_commands.py`

## 2. Documents

- [x] 2.1 Update `CONTEXT.md` and `.agents/skills/project-brain/SKILL.md`, regenerate docs, and pass `devops docs check` and `openspec validate --all --strict`
  - Verification: `$ uv run devops docs check && npm exec --offline -- openspec validate --all --strict`
