# Tasks

## 1. Check and policies

- [x] 1.1 Add the kube-linter check `network-policy-one-type`. On the manifests of `main`, it gives one finding, for `agent-egress`.
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`
- [x] 1.2 Split the policy `agent-egress` into `agent-egress-ingress` and `agent-egress-egress`.
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files && uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [x] 1.3 Name the policy and the check in `docs/CLUSTER.md`, `docs/SERVICE_PATTERNS.md` and `k8s/README.md`.
  - Verification: `$ uv run devops docs check`

## 2. After the release

- Pending an agent: read that Application `devops` is Synced and Healthy at the release, with `kubectl get application devops -n argocd`.
- Pending an agent: read that both policies exist and that `agent-egress` does not, with `kubectl get networkpolicy -n devops`.
