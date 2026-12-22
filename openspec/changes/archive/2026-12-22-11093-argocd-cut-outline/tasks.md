# Tasks

## 1. Behavior

- [x] 1.1 Write failing browser tests of the pixels of the outline and of the label of a focused field
  - Verification: `$ uv run pytest -n 0 -m browser tests/design/test_hosted.py -k "outline or labels"`
- [x] 1.2 Replace the outline rule and the label rule of `src/devops_cli/design/css/hosted/argocd.css`, and build the bundles
  - Verification: `$ make design-tokens && uv run pytest tests/design -q`

## 2. Documents

- [x] 2.1 Update the section "Theme and login page of Argo CD" of `docs/DESIGN.md`
  - Verification: `$ uv run devops docs check`
