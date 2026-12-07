# Tasks

## 1. The manifests (behavior)

- [x] 1.1 Add the rule for `workflows` of `argoproj.io` with the verbs `create`, `delete`, `get` and `list` to Role `roadmap-service-jobs`.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`
- [x] 1.2 Add `admissionpolicy-workflows.yaml` with the policy and the binding, and list it in the kustomization.
  - Verification: `$ kubectl apply --dry-run=server -f k8s/devops/roadmap-service/admissionpolicy-workflows.yaml`
- [x] 1.3 Add the keys `agent`, `research` and `triage` to `k8s/devops/configmap-roadmap-limits.yaml`.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`

## 2. The documents (documents)

- [x] 2.1 State the Role rule, the policy and the four keys in `docs/CLUSTER.md` and `k8s/README.md`.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 6592-let-roadmap-service-create-argo-workflows --strict`

Pending an agent after the release (Argo CD syncs `k8s/devops` at a release tag; a second agent checks the result): run the six checks of the acceptance criteria of #6592 and comment the results. They are the four `kubectl auth can-i` verbs, the server dry runs of `templates`, of `roadmap-resolve`, of `devops-cli-noop` and of `serviceAccountName: default`, and the `roadmap-limits` data. Do not edit the live ConfigMap for a check.
