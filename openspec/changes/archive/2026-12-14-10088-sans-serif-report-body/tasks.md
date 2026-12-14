# Tasks

## 1. Behavior

- [x] 1.1 Add failing regression test in `tests/design/test_report_css.py` for sans-serif report body typography
  - Verification: `$ uv run pytest -n 0 tests/design/test_report_css.py`
- [x] 1.2 Change `body` in `src/devops_cli/design/css/report.css` to `var(--font-family-sans)` and update `docs/DESIGN.md`
  - Verification: `$ uv run pytest -n 0 tests/design/`

## 2. Verification

- [x] 2.1 Validate OpenSpec change and docs
  - Verification: `$ uv run devops openspec validate 10088-sans-serif-report-body && uv run devops docs check`
