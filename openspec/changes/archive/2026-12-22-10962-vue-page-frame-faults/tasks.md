# Tasks

## 1. Behavior

- [x] 1.1 Move `.docs-site__grid` sidebar breakpoint to `breakpoint.lg`, add table wrap rules, use `&nbsp;·` in footer, and export `FONTS_HREF`
  - Verification: `$ uv run pytest -n 0 tests/docs/test_vue_pages.py tests/docs/test_vue_site_icon.py tests/docs/test_vue_site_layout.py -q`
- [x] 1.2 Make external asset check order-independent, add regression test, and expand contrast selectors
  - Verification: `$ uv run pytest -n 0 tests/docs/test_vue_pages.py tests/docs/test_vue_site_layout.py -q`

## 2. Documents

- [x] 2.1 Verify ruff and mypy pass on modified files
  - Verification: `$ uv run ruff check src/devops_cli/docs/vue_pages.py tests/docs/test_vue_pages.py tests/docs/test_vue_site_layout.py`
