# Tasks

## 1. The update of a base image goes first

Kind: configuration. Changes: `.github/renovate.json`, `tests/invariants/test_workflow_contracts.py`.

- [x] 1.1 Write `test_renovate_opens_the_updates_of_the_base_images_first`, which takes the images from the root `Dockerfile`.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_workflow_contracts.py -k base_images_first` (fails on the base)
- [x] 1.2 Set `prPriority: 1` in the five rules.
  - Verification: `$ npx --yes --package renovate@45 -- renovate-config-validator --strict --no-global .github/renovate.json`
