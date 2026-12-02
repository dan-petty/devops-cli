# Design

## Decisions
- **Tag every product image in `k8s/devops/` with `:set-by-environment` and no digest**: Kustomize's `images` transformer replaces name, tag, and digest in environment overlays (`newTag: latest` + `digest`), while applying the un-overlaid base fails image pull on `:set-by-environment` instead of pulling `latest` or triggering `tagNotSpecified` in Polaris.
- **Remove all eight `ignore-check.kube-linter.io/latest-tag` annotations**: `devops ci --check --only kube-linter` runs `kube-linter` with default checks enabled (including `latest-tag`), so removing the suppressions makes CI reject any future untagged image in `k8s/devops/`.
- **Assert base tags and `mcp-server` overlay replacement in `tests/gate/k8s_checks/`**: Update `stage_job.py`, `runner.py`, and `devops_runtime.py` so `devops ci --check --only k8s` verifies both raw `:set-by-environment` tags and overlaid digest rewrites across `service`, `runner`, and `mcp-server`.

## Rejected alternatives
- **Pinning a release tag in `k8s/devops/`**: Rejected because ADR 0040 defers release-tag manifest pinning until the repository cutover (#5134), and Renovate's cutover group lives in the environment repository (#6582).
- **Using `:latest` or keeping digests in `k8s/devops/`**: Rejected because `:latest` pulls a moving image when applied bare, and checking digests into the base conflicts with Image Updater digest management.
- **Adding a custom Python check or Polaris config instead of removing `latest-tag` ignores**: Rejected because `kube-linter` already enforces `latest-tag` on `k8s/devops` in the `kube-linter` CI gate row.
