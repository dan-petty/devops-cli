# Proposal: #7874

## Why

Row 13 of `devops repos onboard` (`service_row` in `src/devops_cli/github/onboard/service_rows.py`) reports `present` as soon as local `service.repos` contains the repository, even when the rendered `devops-cli-config-overrides` ConfigMap that Argo CD deploys in the environment tree lacks it or no environment tree can be read. Adding `--k8s-dir` and comparing the repository against the Kustomize-rendered `devops-cli-config-overrides` ConfigMap ensures row 13 reflects the deployed Service list.

## What Changes

- Add `--k8s-dir` (`OnboardOptions.k8s_dir`) to `devops repos onboard` (`src/devops_cli/commands/repos.py`, `src/devops_cli/github/onboard/model.py`, `src/devops_cli/lang/en/help.py`) and pass it to `resolve_environment` / `find_environment`.
- Render the environment tree's `devops-cli-config-overrides` ConfigMap using `kubectl kustomize` (`build_manifest_path`, applying Argo CD `Application` `spec.source.kustomize` patches when present) and extract `service.repos` from `data.overrides.yaml`.
- Update `service_row` in `src/devops_cli/github/onboard/service_rows.py` so row 13 returns `RowState.PRESENT` only when both local `service.repos` and the rendered `devops-cli-config-overrides` ConfigMap hold the repository; returns `RowState.PENDING` (naming `devops-cli-config-overrides`) on `--plan` or `RowState.PERSON` (naming `devops-cli-config-overrides`, running no deploy commands) on `--confirm` when local `service.repos` holds the repository and the rendered ConfigMap lacks it; and returns `RowState.PERSON` (naming `infra.repos` or `--k8s-dir`) when the rendered ConfigMap cannot be read.
- Update `docs/repos/onboard.md` (and regenerate CLI docs) to document `--k8s-dir` and that row 13 reads the rendered `devops-cli-config-overrides` ConfigMap of the rendered environment tree.

## Capabilities

- `repos-onboard`: Row 13 verification against the Kustomize-rendered `devops-cli-config-overrides` ConfigMap and `--k8s-dir` option support.

## Impact

- Affected modules: `src/devops_cli/github/onboard/service_rows.py`, `src/devops_cli/github/onboard/model.py`, `src/devops_cli/commands/repos.py`, `src/devops_cli/lang/en/help.py`.
- Affected tests: `tests/github/onboard/test_onboard_rows.py`, `tests/commands/test_repos_onboard.py`.
- Affected docs and specs: `docs/repos/onboard.md`, `docs/CLI_REFERENCE.md`, `docs/commands/repos.md`, `openspec/specs/repos-onboard/spec.md`.

## Feasibility

Confirmed in source (`src/devops_cli/github/onboard/service_rows.py:397-399`): `service_row` returns `Row(13, name, RowState.PRESENT)` immediately when `ctx.repo in settings.service.repos` without reading any environment tree or rendered ConfigMap. Local Kustomize overlay rendering via `kubectl kustomize` (`src/devops_cli/k8s/template.py:build_manifest_path`) was verified directly with `Application`-style patches on `ConfigMap/devops-cli-config-overrides`.

## Existing Tool Considered

Kustomize (`kubectl kustomize`, verdict `in-use`, already invoked by `src/devops_cli/k8s/template.py` and `src/devops_cli/k8s/app_render.py`). Rendering the environment tree overlays and Argo CD `Application` `kustomize.patches` reuses Kustomize to produce the merged ConfigMap; parsing `data.overrides.yaml` and returning row states/person steps stays in `service_rows.py` with no new dependency.
