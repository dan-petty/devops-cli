# Tasks

## 1. Hook

- [x] 1.1 Give `check-merge-conflict` the argument `--assume-in-merge` in `.pre-commit-config.yaml`
  - Verification: `$ uv run pre-commit run check-merge-conflict --all-files`

## 2. Documents

- [x] 2.1 Delete the marker lines of `docs/TESTING.md` and the two specs of `roadmap-alternatives`
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`
