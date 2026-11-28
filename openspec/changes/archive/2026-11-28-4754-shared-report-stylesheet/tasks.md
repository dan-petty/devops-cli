# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/design/test_report_css.py`, `tests/design/test_report_template.py`, and `tests/invariants/test_guidelines.py` covering token-only CSS, bundle cascade order, margin-note media queries, report outline sections, postmortem gating, rules-only tables with external captions, status marks, SLO tiles, code scroll boxes, `data-theme`, Google Fonts link, and agent guideline content
  - Verification: `$ uv run pytest -n 0 tests/design/test_report_css.py tests/design/test_report_template.py tests/invariants/test_guidelines.py`
- [x] 1.2 Implement `src/devops_cli/design/css/report.css`, `src/devops_cli/design/report.py` (`report_css`, `render_report`), re-export `report_css` in `src/devops_cli/design/__init__.py`, and add `src/devops_cli/templates/report.html.j2`
  - Verification: `$ uv run pytest -n 0 tests/design/`

## 2. Documents

- [x] 2.1 Add `docs/guidelines/agent-html-artifacts.md` and link it in `docs/guidelines/index.md`
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_guidelines.py`
- [x] 2.2 Validate OpenSpec and pass static CI gates
  - Verification: `$ uv run devops ci --check --only format,lint,docs,openspec,test-tree,startup-imports,security,swallowed-failures,constructs,domain,deps`
