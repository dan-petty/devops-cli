# Proposal

## Why

`devops k8s validate` reports a correct Helm `Chart.yaml` as a manifest that kubeconform could not validate, so each target that holds a Helm chart fails with a HIGH `statusError` finding even when all its manifests are valid (#11582). Helm requires `apiVersion` (`v1` or `v2`) in `Chart.yaml` and no `kind`, while `is_kubernetes_manifest` accepts each YAML document that holds `apiVersion`, so kubeconform receives a file that is no object of a cluster.

## What Changes

- Keep a file named `Chart.yaml` out of `kubernetes_manifests` when each manifest document in it holds no `kind` key. A document with `apiVersion` and no `kind` in another file stays, so a malformed manifest keeps its finding.
- `KubeconformScanner.build_command` then gives kubeconform the remaining manifest paths and no Helm `Chart.yaml`. `KubeconformScanner.is_applicable` returns `False` with the existing message `No Kubernetes manifest in the target` for a target that holds only a Helm `Chart.yaml`.
- Add adapter tests in `tests/security/test_security_kubeconform.py` and command tests in `tests/commands/test_k8s_validate.py`. Update the kubeconform knowledge base page `src/devops_cli/ai/knowledge_base/it_domains/tools/kubeconform.md`.
- A consumer observes the behavior of `devops k8s validate` and of the kubeconform scanner adapter, so the change carries spec deltas for `k8s-validate` and `scanner-adapters`. It changes no command option, message catalog entry, generated document, dependency, manifest or workflow.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-validate`: the delta says that a Helm `Chart.yaml` without a `kind` gives no finding, that a target with only that file is `not_applicable`, and that another file with `apiVersion` and no `kind` stays a finding.
- `scanner-adapters`: the delta says that the kubeconform adapter leaves a `Chart.yaml` without a `kind` out of the manifest list and the kubeconform command, makes a target with only it `not_applicable`, and keeps another file with `apiVersion` and no `kind`.

## Impact

- Code: `src/devops_cli/security/kubeconform.py`.
- Tests: `tests/security/test_security_kubeconform.py`, `tests/commands/test_k8s_validate.py`.
- Documents: `src/devops_cli/ai/knowledge_base/it_domains/tools/kubeconform.md`.
- No command, option, message, setting, metric, dependency, manifest or workflow changes. No generated document changes.

## Feasibility

**Premise verdict:** holds

The premise was confirmed against the source, a probe of the adapter, and kubeconform `v0.8.0` on `PATH` (`kubeconform -v` printed `v0.8.0`):

- `is_kubernetes_manifest` (`src/devops_cli/security/kubeconform.py:66-83`) accepts a YAML file whose document holds `apiVersion` through `_is_manifest_document` (`:51-63`). `kubernetes_manifests` (`:179-197`) excludes only `_is_kustomization_only` (`:159-162`), so it keeps a Helm `Chart.yaml`.
- A probe over a git folder with `ok.yaml` holding a valid ConfigMap and `chart/Chart.yaml` holding `apiVersion: v2`, `name: web` and `version: 1.0.0` printed `kubernetes_manifests`: `[chart/Chart.yaml, ok.yaml]` and `KubeconformScanner().build_command`: `['kubeconform', '-output', 'json', '-kubernetes-version', 'master', '-strict', '.../chart/Chart.yaml', '.../ok.yaml']`. `is_applicable` returned `(True, '')`.
- On the same folder, `kubeconform -output json -kubernetes-version master -strict ok.yaml chart/Chart.yaml` exited 1 with `"filename": "chart/Chart.yaml"`, `"status": "statusError"` and `"msg": "error while parsing: missing 'kind' key"`. With `ok.yaml` alone it exited 0 with `{"resources": []}`.
- A probe over `other.yaml` holding `apiVersion: v1` and `name: web` ran `kubeconform -output json -kubernetes-version master -strict other.yaml` and exited 1 with `"filename": "other.yaml"`, `"status": "statusError"` and `"msg": "error while parsing: missing 'kind' key"`. So another file with `apiVersion` and no `kind` must stay a finding.
- Census: `git ls-files | grep -E '(^|/)Chart\.ya?ml$' | wc -l` returns 0, so no tracked file of this repository changes class and no allowlist is needed.

## Existing Tool Considered

The alternatives check of 2026-12-25 in the issue body records the verdict `none`: it found no open, maintained tool or library that drops a Helm `Chart.yaml` with `apiVersion` and no `kind` out of the kubeconform validation set. The change adds no tool or library and builds the filter in `src/devops_cli/security/kubeconform.py` beside `_is_kustomization_only`. Written cost: about 15 lines of Python and one small helper function, 5 adapter tests and 3 command tests, about 2,500 tokens to build, keep and fix until the code is correct, and about 20 minutes of elapsed work. Internal code deleted: none; the change extends `kubernetes_manifests` and keeps `is_kubernetes_manifest` as it is.
