# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing tests for `hosted_css("homepage")`, rejecting `light`/`dark` modes for `homepage`, and verifying Homepage token layers and CSS map contrast
  - Verification: `$ uv run pytest tests/design/test_hosted.py tests/design/test_tokens.py tests/design/test_contrast.py -n0 -q`
- [x] 1.2 Add `design/sd/hosted/homepage-light.json`, `design/sd/hosted/homepage-dark.json`, `src/devops_cli/design/css/hosted/homepage.css`, update `Makefile` and `src/devops_cli/design/hosted.py`, and run `make design-tokens`
  - Verification: `$ uv run pytest tests/design -n0 -q`

## 2. Documents

Kind: other.

- [x] 2.1 Update `docs/DESIGN.md` to reference `#8882`, `src/devops_cli/design/hosted/homepage.css`, and the Homepage `html.dark` source
  - Verification: `$ uv run devops docs check`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
