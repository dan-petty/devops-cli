# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/output/test_theme_roles.py`, `tests/design/test_roles_ini.py`, and `tests/ui/test_ui_themes.py` covering `roles.ini` key parity, `get_console()` theme + `highlight=False`, `grafana_color`, status rendering (`✓ OK`, `! Warn`, `✗ Fail`, `i Info`), unified severity map across all 4 call sites, zero emoji comparisons in status logic, `ansi_dark`/`ansi_light` syntax themes, `NO_COLOR`, Textual `devops-dark`/`devops-light` themes and settings, and UI status dot words.
  - Verification: `$ uv run devops ci test tests/output/test_theme_roles.py tests/design/test_roles_ini.py tests/ui/test_ui_themes.py`
- [x] 1.2 Implement `roles.ini`, `design` helpers, `Console` theme loading, `StatusRole`/`SecurityStatus` enums and `format_status`, unified `SEV_COLOR_MAP` across `scalars.py`/`scan.py`/`commands/review.py`/`review/report.py`, syntax/UI config settings, `DashboardApp` theme registration, UI status dot words, and `messages.py` role names.
  - Verification: `$ uv run devops ci test tests/output/ tests/design/ tests/ui/ tests/review/ tests/security/ tests/grafana/`

## 2. Quality Gates

- [x] 2.1 Verify formatting, linting, strict typing, docs, openspec, constructs, startup-imports, security, swallowed-failures, domain, and test-tree invariants pass cleanly.
  - Verification: `$ uv run devops ci --check --only format,lint,typecheck,docs,openspec,k8s,test-tree,startup-imports,security,swallowed-failures,constructs,domain`
