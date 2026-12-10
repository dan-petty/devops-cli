# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Set the variable on the stage `agent` and allow and check it in the admission policy.
  Verification: `$ kubectl --context homelab-k3s apply --dry-run=server -f k8s/devops/roadmap-service/admissionpolicy.yaml`
- [x] 1.2 Check the form of the manifests.
  Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`

## 2. Documents

- [x] 2.1 Name the stage agent in the admission policy paragraph of the cluster document.
  Verification: `$ uv run devops docs check`
