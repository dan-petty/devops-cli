# Design

## Decisions

1. **Extend `KubeconformScanner` (`src/devops_cli/security/kubeconform.py`) with `schema_locations: Sequence[str] = ()`**:
   Reuses the existing strict-mode adapter, process execution, and JSON output parser (`parse_kubeconform_json`) instead of duplicating subprocess and finding-parsing code in `tests/gate/k8s_checks/`.
2. **Validate the rendered multi-document YAML in a temporary file (`tests/gate/k8s_checks/kubeconform.py`)**:
   Writes `kustomize(DEVOPS_DIR).stdout` to `<tmpdir>/rendered.yaml` and calls `run_kubeconform_validation`. Because `list_repo_files` accepts a regular file and checks `is_kubernetes_manifest`, `kubeconform` validates only the rendered manifests and never receives a `kustomization.yaml` file.
3. **Apply `k8s/kubeconform-skip.yaml` in the gate check on missing-schema findings**:
   Reads optional `k8s/kubeconform-skip.yaml` mapping `<Kind>: <non-empty reason>`. Any empty or non-string reason fails the check. Missing-schema findings (`could not find schema for <Kind>`) for listed kinds are printed with their reason and excluded from failures; schema validation errors (`statusInvalid`) and unlisted missing schemas always fail.
4. **Copy `kubeconform` via `./.github/actions/devtools-commands` in `Static Analysis` and move `kubeconform` to `RUNNER_TOOLS`**:
   Mirrors `kube-linter`, `trivy`, `tofu`, and `osv-scanner` without introducing `devops install-tools`, and adds `--skip ...,kubeconform` to the `Security Scan` step because `k8s` owns rendered schema validation.

## Rejected alternatives

- **Validate raw source files in `k8s/devops/`**: misses generated manifests and passes `kustomization.yaml` or patch files.
- **Create a new required CI job**: requires ruleset edits and duplicates `kubectl kustomize` rendering already cached inside the `k8s` gate row.
- **Pass `-ignore-missing-schemas`**: silently ignores uncatalogued custom resources instead of failing closed or requiring a documented reason.
- **Use `-skip` flag on `kubeconform` directly**: prevents verifying or printing per-kind skip reasons cleanly and would also skip non-schema errors on a listed kind if combined broadly.
