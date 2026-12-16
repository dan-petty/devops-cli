# Tasks

## 1. Hook and CI (workflow and hook configuration)

- [x] 1.1 Add the hook `vale-test` to `.pre-commit-config.yaml`
  - Verification: `$ uv run pre-commit run vale-test --hook-stage manual --files .vale/styles/STE/SentenceLength.test.yml`
- [x] 1.2 Run the hook in the `OpenSpec` job, and skip it in `make lint` of `Static Analysis`
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files`
- [x] 1.3 Correct the comments of the branch gate, whose group `rest` runs the hook
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_branch_gate_scripts.py`

## 2. Documents

- [x] 2.1 Name the hook in `CONTRIBUTING.md`, `docs/SDLC.md`, `k8s/README.md` and the page of the CI
  quality gate
  - Verification: `$ uv run devops docs check`
