# Tasks

## 1. The tool kind and its check

Kind: behavior. Reads: `src/devops_cli/roadmap/adr.py`, `src/devops_cli/docs/adr_records.py`. Changes: `src/devops_cli/roadmap/adr.py`, `src/devops_cli/docs/adr_records.py`, `tests/roadmap/test_roadmap_adr.py`, `tests/docs/test_docs_adr_records.py`, `tests/invariants/test_adr_records.py`.

- [x] 1.1 Test that `adr_of` parses `kind: tool` and refuses another kind, and that `record_problems` fails a fixture record with `kind: tool` and no section, fails one with a label missing, and passes one with the three facts.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_adr.py tests/docs/test_docs_adr_records.py`
- [x] 1.2 Add the field `kind` to `AdrFrontMatter` and the check to `record_problems`.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py tests/docs/test_docs_adr_records.py`

## 2. Documents

Kind: other. Reads: `docs/adr/README.md`, `ARCHITECTURE.md`. Changes: `docs/adr/README.md`, `ARCHITECTURE.md`.

- [x] 2.1 List `kind` in the front-matter table, add the rule and the template section to `docs/adr/README.md`, and add the adapter item to `ARCHITECTURE.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
