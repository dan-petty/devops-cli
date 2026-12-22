# Tasks

## 1. Behavior

- [x] 1.1 Extend `tests/design/test_hosted.py` layout test to check focus outlines on links and buttons and form-row label contrast in both themes
  - Verification: `$ pytest -n 0 -m browser tests/design/test_hosted.py -k test_argocd_page_follows_the_theme_class_and_not_the_system_theme`
- [x] 1.2 Update `src/devops_cli/design/css/hosted/argocd.css` and rebuild generated bundles with `make design-tokens`
  - Verification: `$ make design-tokens && pytest -n 0 tests/design/test_hosted.py -q`

## 2. Documents

- [x] 2.1 Update `docs/DESIGN.md` limits for Argo CD focus outlines, form-row labels, and non-login filled fields
  - Verification: `$ git diff docs/DESIGN.md`
