# Tasks

## 1. Behavior

- [x] 1.1 Delete `named`, `PremiseKind` and the tests that exist only for them
  - Verification: `$ ! git grep -n "named=" -- src/devops_cli/roadmap/stage && ! git grep -n "MISSING_CHECK" -- src`
- [x] 1.2 Run the roadmap tests
  - Verification: `$ uv run pytest tests/roadmap tests/lang tests/docs`

## 2. Documents

- [x] 2.1 Correct the docstring of `stage_probe.py` and check the documents
  - Verification: `$ uv run devops docs check`
