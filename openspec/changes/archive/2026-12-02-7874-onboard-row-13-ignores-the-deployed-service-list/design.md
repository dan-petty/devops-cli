# Design

## Decisions

1. **Reuse `find_environment` with optional `--k8s-dir` on `devops repos onboard`**: Add `k8s_dir: Path | None = None` to `OnboardOptions` and `--k8s-dir` to `devops repos onboard`. Both `_deploy_tree` and the new ConfigMap check use `k8s_dir`, keeping `--k8s-dir` > project profile > `infra.repos` precedence uniform across `k8s` and `repos onboard`.
2. **Render `devops-cli-config-overrides` via Kustomize overlays and Argo CD Application sources**:
   - Inspect Argo CD Applications from `env.application_dirs` (prioritizing Applications named `devops`, paths mentioning `devops`, `kustomize` patches naming `devops-cli-config-overrides`, and local path sources without external git clones, plus root kustomization overlays if present).
   - When an Application source defines `kustomize` patches (`patches`, `patchesStrategicMerge`, `patchesJson6902`, `configMapGenerator`), render a temporary overlay `kustomization.yaml` referencing `path_source_folder` and run `build_manifest_path(..., local_read=True)`. Avoid running `git` when an Application path source is local to `env.repo` with no `repoURL`.
   - Extract `ConfigMap` objects named `devops-cli-config-overrides` (or `devops-cli-config-overrides-*`) and parse `service.repos` from YAML `data.overrides.yaml`.
3. **Require both local and rendered lists for `RowState.PRESENT` while preserving new-repo `--confirm` flow**:
   - When `ctx.repo` is already in local `settings.service.repos`: return `RowState.PRESENT` only if the rendered ConfigMap was read and contains `ctx.repo`. Return `RowState.PERSON` (naming `infra.repos` and `--k8s-dir`) when no environment tree or rendered `devops-cli-config-overrides` ConfigMap can be read. Return `RowState.PENDING` (with a change naming `devops-cli-config-overrides`) on `--plan` or `RowState.PERSON` (naming `devops-cli-config-overrides`, running no deploy commands) on `--confirm` when the rendered ConfigMap lacks `ctx.repo`.
   - When `ctx.repo` is not in local `settings.service.repos`: `--plan` reports `RowState.PENDING`, and `--confirm` keeps existing ADR 0035 clean-main checks, adds `ctx.repo` to `service.repos`, runs `push-secrets`/`deploy-stack` when `--deploy`, and adds a `PersonStep` for `devops-cli-config-overrides` when the rendered ConfigMap lacks `ctx.repo`.

## Rejected alternatives

- **Reading raw overrides YAML without Kustomize**: Misses Kustomize overlays, patches, and `configMapGenerator` merges applied by Argo CD.
- **Querying the live cluster ConfigMap via `kubectl get configmap`**: Requires cluster credentials during `--plan` and checks cluster drift rather than git declarations.
- **Requiring only the rendered ConfigMap without local `service.repos`**: Hides local `service.repos` drift read by other rows and `--all`.
