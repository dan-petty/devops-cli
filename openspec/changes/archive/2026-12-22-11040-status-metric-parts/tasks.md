# Tasks

## 1. The parts (behavior)

- [x] 1.1 Add the failing tests to `tests/design/test_phosphor.py`: the form, the states, the contrast in both themes, the page at 400 px and forced colors
  - Verification: `$ make test-browser`
- [x] 1.2 Add the parts to `src/devops_cli/design/css/phosphor.css`
  - Verification: `$ uv run pytest tests/design/test_phosphor.py`

## 2. Documents

- [x] 2.1 Name each part, its purpose and its markup in `docs/DESIGN.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- An item of dan-petty/homelab replaces the page rules of the start page with the parts, after a release holds them.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
