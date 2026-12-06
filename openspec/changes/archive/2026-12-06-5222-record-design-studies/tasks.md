# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/roadmap/test_study_line.py`, `tests/roadmap/project_review/test_review_readers.py`, `tests/invariants/test_self_improvement_study_line.py`, and `tests/invariants/test_skills.py`, and confirm failure before edits.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_study_line.py tests/roadmap/project_review/test_review_readers.py tests/invariants/test_self_improvement_study_line.py tests/invariants/test_skills.py`
- [x] 1.2 Implement `StudyLine`, `StudyLineError`, `format_study_link`, and `parse_study_links` in `src/devops_cli/roadmap/signal_link.py`, and `study_lines` in `src/devops_cli/roadmap/project_review/readers.py`.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_study_line.py tests/roadmap/test_signal_link.py tests/roadmap/project_review/test_review_readers.py`

## 2. Documents

- [x] 2.1 Add the `devops-study` marker rule to `docs/SELF_IMPROVEMENT.md` and all three copies of `devops-roadmap/SKILL.md`, then verify `make lint` and invariant tests.
  - Verification: `$ uv run pytest -n 0 -q tests/invariants/test_self_improvement_study_line.py tests/invariants/test_skills.py && uv run devops docs check && uv run devops openspec validate 5222-record-design-studies --strict`
