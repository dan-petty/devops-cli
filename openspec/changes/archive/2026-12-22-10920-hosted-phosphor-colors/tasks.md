# Tasks

## 1. Phosphor colors in the hosted maps

Kind: behavior.

- [x] 1.1 Write failing tests: the nine color variables in each bundle, the colors that each map reads against the table of the design spec, the 12 pairs of text and background, and the computed color of the selected item of each UI
  - Verification: `$ uv run pytest -n 0 tests/design/test_hosted.py tests/design/test_contrast.py`
- [x] 1.2 Add the phosphor entries to `src/devops_cli/design/css/hosted/argocd.css`, `gitea.css` and `homepage.css`, and run `make design-tokens`
  - Verification: `$ uv run pytest -n 0 tests/design/test_hosted.py tests/design/test_contrast.py`
- [x] 1.3 Run the browser test of the selected item of each UI
  - Verification: `$ uv run pytest -m browser -n 0 --timeout=60 tests/design/test_hosted.py`
- [x] 1.4 Scan the maps with the rule `css-color-literal`
  - Verification: `$ uv run pre-commit run ast-grep-scan --hook-stage manual --all-files`

## 2. Documents

Kind: other.

- [x] 2.1 Add the part "Phosphor colors of the hosted maps" to the section "Hosted service UIs" of `docs/DESIGN.md`, and name the change in the row "Hosted service UIs" and in the list of checks
  - Verification: `$ uv run pytest -n 0 tests/design`
- [x] 2.2 Check the documents
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- dan-petty/homelab#1979 replaces the copy of `argocd.css` and the styles of the start page in dan-petty/homelab.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
