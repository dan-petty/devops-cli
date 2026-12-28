# Tasks

## 1. Templates

- [x] 1.1 Add the annotations for the volumes of the two templates
  - Verification: `$ kubectl kustomize k8s/devops | grep -c dev.gvisor.spec.mount`
- [x] 1.2 Lint the render
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 2. Documents

- [x] 2.1 Describe the volumes, the reason and the measured times in `docs/CLUSTER.md`
  - Verification: `$ uv run devops docs check`
