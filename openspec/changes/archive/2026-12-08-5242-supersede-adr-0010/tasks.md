# Tasks

## 1. Decision records and citations

- [x] 1.1 Write `docs/adr/0062-openspec-changes-plan-each-item.md` (`kind: tool`, `supersedes: ["0010"]`, `issue: 5242`, `tracker: 5233`, `<= 1,000` body words) and mark ADR 0010 `superseded` (`superseded-by: ["0062"]`) with its Status History line
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 0 tests/invariants/test_adr_records.py -q`
- [x] 1.2 Update active ADR 0010 citations across `src/`, `tests/`, config, and docs, move the `test_roadmap_adr.py` census case to ADR `0062`, and update the measured count/token comment in `src/devops_cli/config/constants.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 0 tests/invariants/test_adr_superseded_citations.py tests/roadmap/test_roadmap_adr.py tests/roadmap/test_roadmap_alternatives_project_facts.py tests/commands/test_openspec_scaffold.py -q`

## 2. Documents, acceptance, and OpenSpec

- [x] 2.1 Regenerate `docs/adr/README.md` (`devops docs generate`), set `status: accepted` and `body-hash` on ADR `0062`, archive this change, and verify `devops docs check`, `make lint`, and `release_title`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs generate && UV_COMPILE_BYTECODE=0 uv run devops docs check && UV_COMPILE_BYTECODE=0 make lint`

## Workflow follow-up

- Pending a person after the merge: merge the pull request to accept ADR 0062 (`docs/adr/README.md:41`).
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
