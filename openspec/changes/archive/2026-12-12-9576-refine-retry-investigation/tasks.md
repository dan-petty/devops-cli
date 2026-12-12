# Tasks

## 1. Investigation of a retry with a fact finding

- [x] 1.1 Write the failing test: a retry with a `false_premise` or `ignores_existing_code` finding and all decisions sourced runs the investigator once, and a first round, a finding of another type and a round with no finding do not
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_decisions.py`
- [x] 1.2 Add `judge_findings_need_facts` and the gate in `_validate_and_investigate`, and add the paragraph on `judge_findings` to `roadmap_refine_investigation.md`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_decisions.py tests/roadmap/refine/test_roadmap_refine_trust.py`

## 2. Documents

- [x] 2.1 Update "What refine investigates" in `docs/roadmap/refine.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
