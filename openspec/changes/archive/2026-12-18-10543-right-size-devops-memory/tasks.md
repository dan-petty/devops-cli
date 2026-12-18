# Tasks

## 1. Set the memory

Kind: manifest. Reads: `k8s/devops`. Changes: see the task of #10540.

- [x] 1.1 Set the values of the table of #10543, as the commit of this pull request does.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
