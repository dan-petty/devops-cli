# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing tests for Gitea `auto`-only `hosted_css`, no `-light.css`/`-dark.css` or `--is-dark-theme`, no `--color-border` cycle, and Playwright computed properties across themes
  - Verification: `$ uv run pytest tests/design/test_hosted.py tests/design/test_tokens.py -n0 -q`
- [x] 1.2 Update `design/sd/hosted/gitea-*.json`, `src/devops_cli/design/css/hosted/gitea.css`, `src/devops_cli/design/hosted.py`, and `Makefile`, delete obsolete Gitea files, and run `make design-tokens`
  - Verification: `$ uv run pytest tests/design -n0 -q`

## 2. Documents

Kind: other.

- [x] 2.1 Update `docs/DESIGN.md` rows and links for Gitea, Open WebUI, LiteLLM, and `dan-petty/homelab#1031`
  - Verification: `$ uv run devops docs check`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
