# Tasks

## 1. Text

- [x] 1.1 Reword the help of `--timeout` of `devops k8s probe`
  - Verification: `$ uv run devops k8s probe --help`
- [x] 1.2 Correct the scenario of `ci-fail-to-pass` and the requirement of `k8s-environment-root`
  - Verification: `$ uv run devops openspec validate --all --strict`

## 2. Documents

- [x] 2.1 Regenerate the command page
  - Verification: `$ uv run devops docs check`
