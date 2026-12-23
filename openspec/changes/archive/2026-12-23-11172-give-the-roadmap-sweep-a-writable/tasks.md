# Tasks

## 1. Manifest

- [x] 1.1 Mount an `emptyDir` volume at `/home/devops` in `k8s/devops/workflowtemplate-roadmap-sweep.yaml`
  - Verification: `$ uv run devops k8s lint k8s/devops`
  - Verification: `$ kubectl apply --dry-run=server -f k8s/devops/workflowtemplate-roadmap-sweep.yaml`

## Workflow follow-up

- Pending an agent: after the release, `devops gh issue view 10811 --json body` holds no `Read-only file system`, or the issue is closed.
