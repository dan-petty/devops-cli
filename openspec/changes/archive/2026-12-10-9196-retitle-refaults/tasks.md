# Tasks

## 1. One digest for the sweep and the check

Kind: behavior. Reads: `src/devops_cli/roadmap/retitle.py`, `src/devops_cli/roadmap/steps/retitle.py`. Changes: both files and `tests/roadmap/steps/test_roadmap_step_retitle.py`.

- [x] 1.1 Tests for a `checked-at` change, a heading only in the refine section, a changed title or text, no due item and the forms cache fail first.
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_retitle.py -q`
- [x] 1.2 `skip_hash` and the section check read the text of a person; the forms are read only for a due item and held for 1 hour.
  - Verification: `$ uv run pytest tests/roadmap -q -n 4`

## 2. Documents

- [x] 2.1 The spec and the intake document say what the digest covers and how long the forms are held.
  - Verification: `$ uv run devops docs check`
