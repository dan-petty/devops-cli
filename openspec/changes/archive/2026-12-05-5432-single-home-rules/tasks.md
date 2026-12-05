# Tasks: #5432

## 1. Link OpenSpec context to SECURITY.md rule 8 (docs)

- [x] 1.1 Update `openspec/config.yaml` `context` to cite `SECURITY.md` rule 8 without restating private-data placeholders.
  - Verification: `$ ! git grep -n -F 'example.com' -- openspec/config.yaml && uv run pre-commit run openspec-validate --all-files && uv run pytest tests/invariants/test_agents_md.py -q`
