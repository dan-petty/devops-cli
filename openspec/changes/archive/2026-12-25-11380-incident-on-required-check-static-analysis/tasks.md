# Tasks

## 1. Manifest: keep the schemas of the kubeconform hook

Kind: other.

- [x] 1.1 In the hook `kubeconform` of `.pre-commit-config.yaml`, add `-cache` with the folder `${XDG_CACHE_HOME:-$HOME/.cache}/kubeconform` and replace the two schema locations with one template that picks the location by the group.
  Verification: `$ uv run pre-commit run kubeconform --all-files --hook-stage manual && HTTPS_PROXY=http://127.0.0.1:1 NO_PROXY=github.com uv run pre-commit run kubeconform --all-files --hook-stage manual` (both runs pass; the second one cannot reach the schema host)
- [x] 1.2 In the job `static` of `.github/workflows/ci.yml`, give `setup-toolchain` the default cache folders and `~/.cache/kubeconform`.
  Verification: `$ uv run pre-commit run actionlint --all-files --hook-stage manual && uv run pre-commit run zizmor --all-files --hook-stage manual`

## 2. Manifest: run the files of the ast-grep hook in one invocation

Kind: other.

- [x] 2.1 In the hook `ast-grep-scan` of `.pre-commit-config.yaml`, add `require_serial: true` and extend its comment.
  Verification: `$ uv run pre-commit run ast-grep-scan --all-files --hook-stage manual && uv run pytest -n 4 tests/invariants/test_workflow_contracts.py`

## Workflow follow-up

- Pending an agent: after the merge, read the second `Static Analysis` run on `main` and post its conclusion and the time of the hook `kubeconform` in one comment on #11380.
