# Tasks

## 1. The title job runs in the devtools image

Kind: workflows. Changes: `.github/workflows/pr-checks.yml`, `docs/SDLC.md`, `tests/invariants/test_workflow_contracts.py`.

- [x] 1.1 Give the job the image, remove the Node and uv setup steps, and call the programs of the image.
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
  - Verification: `$ git grep -hoE 'devtools:[0-9.]+@sha256:[0-9a-f]+' -- .devcontainer/Dockerfile .github/workflows | sort -u` prints one line
- [x] 1.2 Correct the text of `docs/SDLC.md`.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_workflow_contracts.py`
- [x] 1.3 Add a test that each workflow holds the devtools pin of `.devcontainer/Dockerfile`.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_workflow_contracts.py -k devtools_image` fails with an older pin in `pr-checks.yml` and passes with the pin of the Dockerfile
- [x] 1.4 The check `Semantic PR title` passes on the pull request with the programs of the image.
