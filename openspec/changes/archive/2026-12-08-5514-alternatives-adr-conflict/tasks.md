# Tasks

## 1. Red tests

- [x] 1.1 Write failing tests in `tests/roadmap/test_roadmap_alternatives_adr_conflict.py` covering confirmed conflict write + block line, unconfirmed drop cases (missing ADR, chosen option, missing quote), missing `docs/adr/` zero-extra-calls, `decode_job_record`, `plan`-mode no-op in refine, and `on`-mode `NextStep.EDIT` set + clear after body edit and clean recheck
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/test_roadmap_alternatives_adr_conflict.py -q`

## 2. Implementation

- [x] 2.1 Implement `AdrConflict`, confirmation helper in `adr.py` / `alternatives.py`, `AlternativesRecordKey.ADR_CONFLICT`, `RoadmapAlternativesConfig.adr_conflicts`, block rendering + result logging, and `refine` `on`-mode `NextStep.EDIT`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/test_roadmap_alternatives_adr_conflict.py tests/roadmap/test_roadmap_adr.py tests/roadmap/test_roadmap_alternatives.py -q`

## 3. Documents and OpenSpec

- [x] 3.1 Update `src/devops_cli/ai/tasks/roadmap_alternatives.md`, `docs/roadmap/alternatives.md`, and `docs/roadmap/refine.md`, regenerate configuration docs if needed, and verify `devops docs check` and `make lint`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs generate && UV_COMPILE_BYTECODE=0 uv run devops docs check && UV_COMPILE_BYTECODE=0 make lint`

## Workflow follow-up

- Pending an agent: after the merge and release, read result lines of 5 `devops-cli` items in mode `plan` showing `adr_conflict` (earliest 1 day after release, latest 14 days after release) and post them in a comment on `#5514`.
- Pending an agent: once 30+ `devops-cli` items in mode `plan` are labeled with no false conflicts (verified by a second agent), set `roadmap.alternatives.adr_conflicts` to `on` via configuration pull request and post label counts on `#5514`.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
