## 1. Preview Stack Manifests
- [x] Add `k8s/preview/kustomization.yaml`, `configmap.yaml`, `deployment.yaml`, and `service.yaml`
- [x] Verify `kubectl kustomize k8s/preview` renders with zero cluster-scoped objects and zero Secret references

## 2. Workflow, Docs, and Verification
- [x] Add `.github/workflows/preview-image.yml` gated on `preview` label and same-repository pull requests
- [x] Document the preview path in `docs/CLUSTER.md`
- [x] Add `tests/k8s/test_k8s_preview.py` and run `actionlint`, `zizmor`, `kube-linter`/`kubeconform`, and `openspec validate`
