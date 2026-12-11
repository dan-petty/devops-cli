# Tasks: #7058

- [x] 1.1 Add failing tests in `tests/ai/research/test_research_store.py` for empty and whitespace-only `PageText.text` raising `ValidationError(field="text")` with zero Qdrant writes.
- [x] 1.2 Guard `not page.text.strip()` in `_check_page` (`src/devops_cli/ai/research/store.py`).
- [x] 1.3 Run tests, `ruff`, `mypy --strict`, `openspec validate --all --strict`, and archive `7058-refuse-empty-page-research-ingest`.
