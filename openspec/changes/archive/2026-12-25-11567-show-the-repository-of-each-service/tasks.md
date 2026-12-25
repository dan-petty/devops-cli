# Tasks

## 1. The repositories of a service (behavior)

- [x] 1.1 Write the failing tests in `tests/k8s/test_k8s_catalog.py`: one repository, two repositories, no Application, and an Application with an absent or empty label
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_k8s_catalog.py`
- [x] 1.2 Read the labels in `src/devops_cli/k8s/catalog.py`, and show the repositories in `CATALOG.md` and in the JSON output
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_k8s_catalog.py -k shows_the_repositories`
- [x] 1.3 Refuse an Application with no labels in `devops k8s catalog --check`
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_k8s_catalog.py -k check_refuses`

## 2. Documents

- [x] 2.1 Describe the column and the check in the help text, `k8s/README.md` and the generated command pages
  - Verification: `$ uv run pre-commit run docs-check --hook-stage manual --all-files`

## Workflow follow-up

- Pending an agent: the homelab pull request that updates devops-cli to the release with this change runs `make k8s-catalog` and commits `k8s/CATALOG.md`.
