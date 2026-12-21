# Tasks

## 1. The output line shows after the intro (behavior)

Kind: behavior. Reads: `src/devops_cli/design/css/phosphor.css` (the motion block), `tests/support/chrome.py`.
Changes: `src/devops_cli/design/css/phosphor.css`, `tests/design/test_phosphor.py`.

- [x] 1.1 Add the failing browser test: after each animation of the hero prompt has finished, the output line and the cursor are opaque and the typed command has no clipped part.
  - Verification: `$ make test-browser`
- [x] 1.2 Give the animation of `.phosphor-hero__output` the timing function `step-start` and a delay of 11 steps.
  - Verification: `$ uv run pytest tests/design/test_phosphor.py`

## Workflow follow-up

- retric-ai/retric.ai holds a copy of the layer in `assets/design/`. Its pull request 7 runs `devops design export --out assets/design` again after this change merges.
- Pending a person: the merge of the pull request, because only a person merges a pull request outside homelab.
