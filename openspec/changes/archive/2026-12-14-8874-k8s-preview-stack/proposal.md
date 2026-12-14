# Change: Add credential-free `k8s/preview` stack and label-gated preview image workflow (#8874)

## Why
Argo CD plans one preview Application per pull request carrying the `preview` label (`dan-petty/homelab#331`), reading `k8s/preview` at the head commit. This repository lacked `k8s/preview`, published no preview Service image for labelled pull requests, and did not document the preview path in `docs/CLUSTER.md`.

## What Changes
- Add `k8s/preview/` (`kustomization.yaml`, `configmap.yaml`, `deployment.yaml`, `service.yaml`) with no cluster-scoped object, no `Namespace` object, and no `Secret` or Secret reference, running `roadmap-service` with `service.preview: true` (#9558).
- Add `.github/workflows/preview-image.yml` building and pushing `ghcr.io/<repo>/service:<head-sha>` on same-repository pull requests carrying the `preview` label, skipping unlabelled and fork pull requests.
- Document the preview stack path in `docs/CLUSTER.md`.
- Add validation tests in `tests/k8s/test_k8s_preview.py`.

## Impact
- Affected specs: `service-preview-mode`
- Affected manifests: `k8s/preview/`
- Affected workflows: `.github/workflows/preview-image.yml`
- Affected docs: `docs/CLUSTER.md`
- Affected tests: `tests/k8s/test_k8s_preview.py`
