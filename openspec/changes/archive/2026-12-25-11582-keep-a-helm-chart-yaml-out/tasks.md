# Tasks

## 1. Behavior: keep a Helm Chart.yaml without a kind out of kubeconform

Kind: behavior. Changes: `src/devops_cli/security/kubeconform.py`, `tests/security/test_security_kubeconform.py`, `tests/commands/test_k8s_validate.py`.

- [x] 1.1 In `tests/security/test_security_kubeconform.py`, add tests for a folder with a valid ConfigMap in `ok.yaml` and a real `chart/Chart.yaml` with `apiVersion: v2`, `name: web` and `version: 1.0.0`: `kubernetes_manifests` returns `ok.yaml` and no `chart/Chart.yaml`; `KubeconformScanner().build_command` contains the path of `ok.yaml` and no item that ends with `Chart.yaml`; a folder with only `chart/Chart.yaml` gives `KubeconformScanner().is_applicable` equal to `(False, "No Kubernetes manifest in the target")`. Add a test that `other.yaml` with `apiVersion: v1` and no `kind` stays in `kubernetes_manifests`, and a test that a `Chart.yaml` holding `apiVersion: v1` and `kind: ConfigMap` stays in the list. Keep the existing exact-argv assertions and `argv[6:]` slices unchanged.
  - Verification: `$ uv run pytest -n 4 tests/security/test_security_kubeconform.py` (the Chart.yaml cases fail before task 1.3; the `other.yaml` and `Chart.yaml` with a `kind` cases pass before it)
- [x] 1.2 In `tests/commands/test_k8s_validate.py`, add a test that runs `devops k8s validate` on a folder with a valid ConfigMap in `ok.yaml` and `chart/Chart.yaml` with `apiVersion: v2`, `name: web` and `version: 1.0.0`, with the kubeconform fake answering `{"resources": []}` and exit 0: assert exit 0, no output finding for `chart/Chart.yaml`, and kubeconform arguments contain the path of `ok.yaml` and no item ending with `Chart.yaml`. Add a test for a folder with only `chart/Chart.yaml`: assert exit 1, no pass, `No Kubernetes manifest in the target`, and no kubeconform run. Add a test that scripts the captured `v0.8.0` `statusError` report of `design.md` for `other.yaml` holding `apiVersion: v1` and no `kind` beside `ok.yaml`: assert kubeconform starts with `other.yaml` and `ok.yaml`, prints the finding for `other.yaml`, and exits 1.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_k8s_validate.py` (the Chart.yaml cases fail before task 1.3; the `other.yaml` case passes before it)
- [x] 1.3 In `src/devops_cli/security/kubeconform.py`, add the module-level constant `_CHART_METADATA_FILENAME: Final = "Chart.yaml"` and the helper `_is_chart_metadata_only(path)` that returns `False` for another file name, parses the manifest documents with `_parse_documents` and `_is_manifest_document`, and returns `True` when at least one manifest document exists and each has no `kind` key. Add `and not _is_chart_metadata_only(path)` to the filter in `kubernetes_manifests` beside `_is_kustomization_only`. Update the docstrings of `kubernetes_manifests`, `KubeconformScanner.is_applicable` and `KubeconformScanner.build_command` to name the Helm `Chart.yaml` that stays out. Do not change `is_kubernetes_manifest`.
  - Verification: `$ uv run pytest -n 4 tests/security/test_security_kubeconform.py tests/commands/test_k8s_validate.py`

## 2. Documents: state the Chart.yaml rule in the kubeconform knowledge base

Kind: documents. Changes: `src/devops_cli/ai/knowledge_base/it_domains/tools/kubeconform.md`.

- [x] 2.1 Update `src/devops_cli/ai/knowledge_base/it_domains/tools/kubeconform.md` to state that the adapter leaves out a file named `Chart.yaml` when each manifest document in it holds no `kind`, that a `Chart.yaml` holding a manifest document with a `kind` stays, that another file with `apiVersion` and no `kind` stays a finding, and that a target with only a Helm `Chart.yaml` is `not_applicable` with exit code 1.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11582-keep-a-helm-chart-yaml-out`.
- Pending an agent: run `uv run pytest -n 4 tests/security/test_security_kubeconform.py tests/commands/test_k8s_validate.py` on `origin/main` after the merge and post the result in one comment on the item.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
