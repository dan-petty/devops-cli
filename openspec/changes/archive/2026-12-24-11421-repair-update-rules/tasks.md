# Tasks

## 1. The rules of `.github/renovate.json`

Kind: config. Changes: `.github/renovate.json`.

- [x] 1.1 The group `pydantic-ai` takes a major version, the groups `ruff` and `rumdl` and the note for Features are gone, and the limit of Python is `<3.16.0`
  - Verification: `$ npx --yes --package renovate@45.51.0 -- renovate-config-validator --strict --no-global .github/renovate.json`
  - Verification: `$ uv run pytest tests/invariants/test_workflow_contracts.py -q -k renovate`

## 2. The Features of the dev container

Kind: config. Changes: `.devcontainer/image/devcontainer.json`, `.devcontainer/image/devcontainer-lock.json`, `docs/DEVCONTAINER_USAGE.md`.

- [x] 2.1 Each Feature has the exact version of the lock file
  - Verification: `$ uv run pytest tests/invariants/test_devcontainer_config.py -q`
- [x] 2.2 `docs/DEVCONTAINER_USAGE.md` tells how the lock file follows an update of a Feature
  - Verification: `$ uv run devops docs check`

## 3. The texts about a held update

Kind: documents. Changes: `docs/ROUTINE_TASKS.md`, `openspec/specs/renovate-service/spec.md`.

- [x] 3.1 `docs/ROUTINE_TASKS.md` and the spec `renovate-service` name the three ways to a new try of a held branch
  - Verification: `$ grep -n 'tries again with a new version' docs/ROUTINE_TASKS.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the next run of Renovate, read the Dependency Dashboard with `uv run devops gh api repos/dan-petty/devops-cli/issues/6030 --jq .body`. It lists one update for `pydantic-ai` and its harness, and the updates of `common-utils` and `podman-in-podman`. Post the three lines on the item.
- Pending an agent: read the files of the first pull request of a Feature update with `uv run devops gh pr diff <number> --name-only`. They hold `.devcontainer/image/devcontainer-lock.json`. Post the list on the item. Without that file the test of task 2.1 fails, so the pull request does not merge.
- Pending an agent: after the pull request of the group `pydantic-ai` merges, delete the branch of the `fastmcp` update once, which the Dependency Dashboard lists under "Pending Status Checks". The next run of Renovate makes it again, uv can lock it then, and the run after that opens its pull request. Post the number of the pull request on the item.
