# Tasks

## 1. The template

Kind: other. Manifests.

- [x] 1.1 Set `agent-tmp` and `agent-home` of CronJob `roadmap-stage` to 4Gi
  - Verification: `$ kubectl kustomize k8s/devops`

## 2. Live proof

Kind: other. Manifests.

- [ ] 2.1 After the sync, run one stage Job and read its three containers
  - Verification: `$ uv run devops k8s run-job --template stage --repo dan-petty/devops-cli --item 7971 -- roadmap stage --repo dan-petty/devops-cli --job-item 7971 --confirm`
