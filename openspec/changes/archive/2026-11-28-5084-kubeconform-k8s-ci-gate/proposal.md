# Proposal: #5084

## Why

No CI job validates the rendered product Kubernetes manifests in `k8s/devops/` against OpenAPI and CRD schemas (#5084). The `Security Scan` step of `.github/workflows/ci.yml` runs `uv run devops scan report`, but `kubeconform` is not copied into the `Static Analysis` job, so `scan report` skips `kubeconform` with a warning while custom resources (`CronWorkflow`, `WorkflowTemplate`, `ServiceMonitor`, `Middleware`) also lack CRD schema locations in `KubeconformScanner`.

## What Changes

- **Extend `KubeconformScanner` and `run_kubeconform_validation`** in `src/devops_cli/security/kubeconform.py` to accept extra `schema_locations` and append `-schema-location <value>` flags in `build_command`.
- **Add `tests/gate/k8s_checks/kubeconform.py`** to the `k8s` row of `devops ci`:
  - Validates the rendered `kubectl kustomize k8s/devops` output (never `kustomization.yaml`) in strict mode via `run_kubeconform_validation`.
  - Passes `-schema-location default` and the commit-pinned `datreeio/CRDs-catalog` URL (`b50f3fbc45169a14b6d2d3f767b32fd96ef4a3fa`).
  - Fails when `kubeconform` is missing on `PATH`, on schema errors, or on missing CRD schemas unless `k8s/kubeconform-skip.yaml` lists the kind with a non-empty reason (printing the recorded reason when skipped).
- **Update `.github/workflows/ci.yml`** in the `static` (`Static Analysis`) job:
  - Add `kubeconform` to the `devtools-commands` step so pinned `kubeconform` is on `PATH` without `devops install-tools`.
  - Add `kubeconform` to the `--skip` list of `Security Scan` because the `k8s` row owns schema validation of the rendered product manifests.
- **Update `src/devops_cli/roadmap/runner_tools.py`** so `kubeconform` moves from `NOT_IN_RUNNER` to `RUNNER_TOOLS` (`gate:static`, checked with `kubeconform -v`).
- **Update `openspec/specs/scanner-adapters/spec.md` and `openspec/specs/ci-gate-rows/spec.md`** and add tests in `tests/security/test_security_kubeconform.py` and `tests/ci/test_k8s_kubeconform_gate.py`.

## Capabilities

- `scanner-adapters`: `KubeconformScanner` and `run_kubeconform_validation` accept extra `-schema-location` values.
- `ci-gate-rows`: The `k8s` row validates rendered `k8s/devops/` manifests with `kubeconform`, a pinned `datreeio/CRDs-catalog` commit SHA, reasoned `k8s/kubeconform-skip.yaml` exceptions, and fail-closed handling when `kubeconform` is absent; `.github/workflows/ci.yml` installs `kubeconform` from `devtools-commands` and skips `kubeconform` in `Security Scan`.

## Impact

- `Static Analysis` now fails if any rendered manifest under `k8s/devops/` has a schema error or an uncatalogued, unskipped custom resource kind.
- All 59 objects currently rendered from `k8s/devops/` (`CronWorkflow`, `WorkflowTemplate`, `ServiceMonitor`, `Middleware`, and core Kubernetes kinds) validate cleanly with zero errors against `datreeio/CRDs-catalog` commit `b50f3fbc45169a14b6d2d3f767b32fd96ef4a3fa`.

## Feasibility

Verified on `origin/main` in this devcontainer (`kubeconform v0.8.0`):
- `kubectl kustomize k8s/devops | kubeconform -strict -summary -schema-location default -schema-location "https://raw.githubusercontent.com/datreeio/CRDs-catalog/b50f3fbc45169a14b6d2d3f767b32fd96ef4a3fa/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json" -output json -` reported `valid: 59, invalid: 0, errors: 0, skipped: 0`.
- `tests/gate/k8s_checks/product_tree.py` rejects tracked non-Markdown files under `k8s/` outside `k8s/devops/`, and because all 59 rendered objects already have catalog schemas, no `k8s/kubeconform-skip.yaml` file needs to be committed; `load_kubeconform_skips` treats a missing skip file as empty and loads `k8s/kubeconform-skip.yaml` when present.

## Existing Tool Considered

Reuses `yannh/kubeconform` (Apache-2.0, v0.8.0 in the pinned devtools image) and the commit-pinned `datreeio/CRDs-catalog` schema repository. No custom schema validator or new tool wrapper is built.
