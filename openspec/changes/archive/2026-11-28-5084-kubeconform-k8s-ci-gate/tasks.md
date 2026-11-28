# Tasks

## 1. Fail-to-pass tests

- [x] 1.1 Write failing tests for extra `schema_locations` in `KubeconformScanner` / `run_kubeconform_validation`, the `k8s` row kubeconform validator (strict render validation, pinned CRDs-catalog SHA without `main`, skip-file handling, missing-binary failure), and `RUNNER_TOOLS` registration
  - Verification: `$ uv run pytest -n 0 tests/security/test_security_kubeconform.py tests/commands/k8s/test_k8s_kubeconform_gate.py`

## 2. Implementation

- [x] 2.1 Add `schema_locations: Sequence[str] = ()` to `KubeconformScanner.build_command` and `run_kubeconform_validation` in `src/devops_cli/security/kubeconform.py`
  - Verification: `$ uv run pytest -n 0 tests/security/test_security_kubeconform.py`
- [x] 2.2 Add `tests/gate/k8s_checks/kubeconform.py` with `kubeconform_command`, `load_kubeconform_skips`, `kubeconform_problems`, and `check_product_manifests_match_kubeconform_schemas`
  - Verification: `$ uv run devops ci --check --only k8s --no-cache`
- [x] 2.3 Update `.github/workflows/ci.yml` (`static` `devtools-commands` + `Security Scan` `--skip ...,kubeconform`) and `src/devops_cli/roadmap/runner_tools.py` (move `kubeconform` to `RUNNER_TOOLS` with `gate:static`)
  - Verification: `$ uv run pytest -n 0 tests/commands/k8s/test_k8s_kubeconform_gate.py tests/roadmap/test_roadmap_runner_tools.py`

## 3. Gates and checks

- [x] 3.1 Verify full CI static checks, fail-to-pass replay against `origin/main`, and OpenSpec archive
  - Verification: `$ uv run devops ci --check --only lint,format,typecheck,openspec,k8s,test-tree --no-cache && uv run devops ci fail-to-pass --base origin/main`
