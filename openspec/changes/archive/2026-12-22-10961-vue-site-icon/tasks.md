# Tasks

## 1. Behavior

- [x] 1.1 Emit `assets/icon.svg` and add `<link rel="icon" type="image/svg+xml">` in `src/devops_cli/docs/vue_pages.py`
  - Verification: `$ uv run pytest tests/docs/test_vue_site_icon.py -q`

## 2. Documents

- [x] 2.1 Validate OpenSpec archive and tests
  - Verification: `$ uv run devops openspec archive 10961-vue-site-icon`
