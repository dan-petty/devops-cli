# Tasks

## 1. Documentation and Tests

- [x] 1.1 Add failing docs test for `docs/roadmap/intake.md` shadow privacy text
  - Verification: `$ uv run pytest -n 0 tests/docs/test_docs.py -k test_intake_doc_shadow_mode_names_jev_passthrough`
- [x] 1.2 Update `docs/roadmap/intake.md` under `### Mode \`shadow\`` and archive OpenSpec change
  - Verification: `$ uv run pytest -n 0 tests/docs/test_docs.py && uv run devops docs check`
