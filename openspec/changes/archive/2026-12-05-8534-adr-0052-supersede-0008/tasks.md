# Tasks

## 1. Record ADR 0052 and supersede ADR 0008

Kind: other. Reads: `docs/adr/README.md`, `src/devops_cli/docs/adr_records.py`. Changes: `docs/adr/0052-argo-workflows-is-the-engine-of-the-roadmap-jobs.md` (new), `docs/adr/0008-argo-workflows-run-the-roadmap-jobs-after-a-measured-go.md`, `docs/adr/README.md`, `src/devops_cli/config/constants.py`.

- [x] 1.1 Write ADR 0052 with `kind: tool`, `status: accepted`, `issue: 8534`, `tracker: 5233`, `supersedes: ["0008"]` and the `body-hash` of its body.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py`
- [x] 1.2 Set `status: superseded`, `superseded-by: ["0052"]` and the line `Superseded by ADR 0052.` on ADR 0008, and generate the index of `docs/adr/README.md`.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py tests/invariants/test_adr_superseded_citations.py`
- [x] 1.3 Write the count and the total of the records in force in the comment of `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_adr.py`

## 2. Tests and specs

Kind: other. Reads: `tests/invariants/test_adr_superseded_citations.py`. Changes: `tests/roadmap/test_roadmap_alternatives.py`, `tests/roadmap/test_brain_digest.py`, `tests/roadmap/test_roadmap_adr.py`, `openspec/specs/roadmap-alternatives/verdicts/spec.md`, `openspec/specs/roadmap-alternatives/adr/spec.md`, `openspec/specs/project-brain/digest/spec.md`.

- [x] 2.1 Change the synthetic ADR 8 of the alternatives and digest tests to numbers from 9001, and change the census and replay cases of `tests/roadmap/test_roadmap_adr.py` to ADR 0052 and ADR 0049.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_adr.py tests/roadmap/test_roadmap_alternatives.py tests/roadmap/test_brain_digest.py`
- [x] 2.2 Write the spec deltas for the scenarios whose numbers change.
  - Verification: `$ uv run devops openspec check`

## 3. Documents

Kind: other. Reads: `docs/SERVICE_PATTERNS.md`, `docs/roadmap/jobs.md`. Changes: `docs/SERVICE_PATTERNS.md`, `docs/roadmap/jobs.md`.

- [x] 3.1 Cite ADR 0052 in WK2, in TL1 and in the engine item of `docs/roadmap/jobs.md`.
  - Verification: `$ ! git grep -n -F -e "ADR 0008" -e "0008-argo" -- src .github docs/SERVICE_PATTERNS.md docs/roadmap/jobs.md tests/roadmap/test_roadmap_alternatives.py tests/roadmap/test_brain_digest.py`

## Workflow follow-up

- The checks that refuse a WorkflowTemplate with no deadline, pod GC or TTL, and that run `argo lint`, are the work of #8539.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
