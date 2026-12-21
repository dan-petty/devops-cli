# Tasks

## 1. The three gaps (behavior)

Kind: behavior. Reads: `src/devops_cli/design/css/phosphor.css` (card, link card, steps).
Changes: `src/devops_cli/design/css/phosphor.css`, `tests/design/test_phosphor.py`.

- [x] 1.1 Add the failing tests: the four declarations, and the path of a link card on one line in Google Chrome.
  - Verification: `$ make test-browser`
- [x] 1.2 Set the three margins.
  - Verification: `$ uv run pytest tests/design/test_phosphor.py`

## Workflow follow-up

- retric-ai/retric.ai runs `devops design export --out assets/design` again in its pull request 7 after this change merges.
- Pending a person: the merge of the pull request, because only a person merges a pull request outside homelab.
