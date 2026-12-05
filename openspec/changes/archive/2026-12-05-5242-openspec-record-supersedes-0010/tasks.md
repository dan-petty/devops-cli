# Tasks

## 1. Record ADR 0053 and supersede ADR 0010

Kind: other. Reads: `docs/adr/README.md`, `src/devops_cli/docs/adr_records.py`, `tests/roadmap/test_roadmap_adr.py`. Changes: `docs/adr/0053-openspec-changes-plan-each-item.md` (new), `docs/adr/0010-openspec-is-the-spec-and-change-proposal-layer.md`, `docs/adr/README.md`, `src/devops_cli/config/constants.py`.

- [x] 1.1 Write ADR 0053 with `status: accepted`, `kind: tool` and the `body-hash` of its body.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py`
- [x] 1.2 Set `status: superseded` and `superseded-by` on ADR 0010 and add its Status History line.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py`
- [x] 1.3 Write the count and the total of tokens of the records in force in the comment of `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_adr.py`

## 2. Move the citations of ADR 0010

Kind: other. Reads: `tests/invariants/test_adr_superseded_citations.py`. Changes: the files of the proposal that cite ADR 0010.

- [x] 2.1 Cite ADR 0053 or #1753 in `src/`, `tests/`, `.github/`, the configuration files and the documents, and read ADR 0053 in the census case.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_superseded_citations.py tests/roadmap/test_roadmap_adr.py tests/roadmap/test_roadmap_alternatives_project_facts.py tests/commands/test_openspec_scaffold.py`

## 3. Spec and documents

Kind: other. Reads: `openspec/specs/roadmap-alternatives/verdicts/spec.md`. Changes: the same spec by a MODIFIED delta, and `docs/SDLC.md`.

- [x] 3.1 Modify the scenario "An ADR that adopts the tool" so that it names no record, and write the label `openspec validate` in the hook diagram of `docs/SDLC.md`.
  - Verification: `$ npm exec --offline -- openspec validate --all --strict`
- [x] 3.2 Generate the index of `docs/adr/README.md`.
  - Verification: `$ uv run devops docs check`
