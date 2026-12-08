# Tasks

## 1. ConfigMap Change

- [x] 1.1 Set `roadmap.fix_conflict.mode: "on"` beside `fix_checks` in `k8s/devops/configmap.yaml`, citing owner decision D9 in `#5482`
  - Verification: `$ git diff k8s/devops/configmap.yaml`

## 2. Verification

- [x] 2.1 Validate OpenSpec, run manual `kubeconform` and `kube-linter` hooks, and run `make lint`
  - Verification: `$ UV_COMPILE_BYTECODE=0 make lint`
