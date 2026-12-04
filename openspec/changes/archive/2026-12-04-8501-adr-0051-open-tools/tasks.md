# Tasks

## 1. Record ADR 0051 and keep the token margin

Kind: other. Reads: `docs/adr/README.md`, `src/devops_cli/docs/adr_records.py`, `tests/roadmap/test_roadmap_adr.py`, `tests/roadmap/test_roadmap_limit_classes.py`. Changes: `docs/adr/0051-open-tools-own-child-stops-retries-subtasks-deadlines.md` (new), `docs/adr/README.md`, `src/devops_cli/config/constants.py`, `tests/roadmap/test_roadmap_adr.py`.

- [x] 1.1 Write ADR 0051 from the draft of #8501 with `status: accepted`, `issue: 8501` and the `body-hash` of its body.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py`
- [x] 1.2 Raise `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` to 11300, and write the count and the total of the records in force in its comment.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_adr.py tests/roadmap/test_roadmap_limit_classes.py`

## 2. Documents

Kind: other. Reads: `docs/adr/README.md`. Changes: `docs/adr/README.md`.

- [x] 2.1 Replace the budget rule of `docs/adr/README.md`, and generate the index row of ADR 0051.
  - Verification: `$ uv run devops docs check`
