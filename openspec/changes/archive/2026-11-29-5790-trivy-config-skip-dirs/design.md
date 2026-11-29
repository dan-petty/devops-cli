# Design: Skip third-party packages and test fixtures in trivy config

## Decisions

1. **Move `--skip-dirs` into `build_trivy_scan_cmd` guarded on `config`**: `TrivyConfigScanner.build_command` calls `super().build_command`, which calls `build_trivy_scan_cmd`, and `plan_trivy_scan` also calls `build_trivy_scan_cmd`. Emitting `CONST_TRIVY_CONFIG_SKIP_DIRS` inside `build_trivy_scan_cmd` only when `scan_type == CONST_TRIVY_CONFIG_SCAN_TYPE` keeps `fs` and `image` commands unchanged while passing each skip pattern once across all `trivy config` entry points.
2. **Retain `.venv` and `**/.venv` alongside `**/node_modules` and `tests/fixtures`**: Extends the existing `CONST_TRIVY_CONFIG_SKIP_DIRS` tuple so both root and nested virtualenvs remain skipped while skipping Node packages and fixture manifests.
3. **Remove fixture ignore entry from `.trivyignore.yaml`**: With `tests/fixtures` skipped directly by `trivy config`, the expired `KSV-0014` ignore entry for `tests/fixtures/prompt_adversaries/kubernetes_adversary.yaml` is removed.
