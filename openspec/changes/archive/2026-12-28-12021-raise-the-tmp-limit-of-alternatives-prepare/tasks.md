# Tasks

## 1. Manifest

- [x] 1.1 Set `sizeLimit: 1Gi` for the volume `prepare-tmp` in `k8s/devops/workflowtemplate-roadmap-alternatives.yaml`
  - Verification: `$ uv run devops k8s lint k8s/devops`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
  - Verification: `$ kubectl kustomize k8s/devops | yq 'select(.kind == "WorkflowTemplate" and .metadata.name == "roadmap-alternatives") | .spec.templates[].volumes[] | select(.name == "prepare-tmp") | .emptyDir.sizeLimit'` prints `1Gi`
  - Verification: `$ kubectl kustomize k8s/devops | yq 'select(.kind == "WorkflowTemplate" and .metadata.name == "roadmap-alternatives")' | kubectl apply --dry-run=server -f -`

## Workflow follow-up

- Pending an agent: after the rollout, `kubectl -n devops get workflowtemplate roadmap-alternatives -o jsonpath='{.spec.templates[*].volumes[?(@.name=="prepare-tmp")].emptyDir.sizeLimit}'` prints `1Gi`. Post the result in one comment on #12021.
- Pending an agent: 24 hours after the rollout, `uv run devops k8s logs --query '{namespace="devops"} |= "reason=Evicted" |= "alternatives" |= "prepare-tmp"' --since 24h --format json` gives 0 entries. Post the result in one comment on #12021.
