# Tasks

## 1. Behavior

- [x] 1.1 Add the browser tests of the login page, the filled fields, the layout page, the error page and the standalone bundles to `tests/design/test_hosted.py`, with the upstream rules in `tests/fixtures/argocd_ui/`, and see them fail
  - Verification: `$ uv run pytest -m browser -n 0 tests/design/test_hosted.py`
- [x] 1.2 Change the two Argo CD configs in `design/sd/hosted/` and the map `src/devops_cli/design/css/hosted/argocd.css`, and build the bundles
  - Verification: `$ make design-tokens && uv run pytest tests/design`

## 2. Documents

- [x] 2.1 State the theme signal, the login page, the sidebar and the error page in `docs/DESIGN.md`
  - Verification: `$ uv run devops docs check`
