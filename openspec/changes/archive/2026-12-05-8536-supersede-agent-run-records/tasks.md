# Tasks

## 1. Records
- [x] 1.1 Add ADR 0058, supersede ADR 0018, ADR 0030 and ADR 0036, and add the row of `SECURITY.md`
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py tests/docs/test_docs_adr_records.py`
- [x] 1.2 Move the citations to ADR 0058 and write the count and the tokens in the comment of the constant
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_superseded_citations.py tests/roadmap/test_roadmap_adr.py`

## 2. Code and specs
- [x] 2.1 Delete `roadmap/run_output.py`, its test and the spec `roadmap-run-output`, and delete the test of ADR 0030
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_app_identity.py tests/roadmap/test_roadmap_run_job.py`

## 3. Documents
- [x] 3.1 Generate the index of the records and check the documents
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
