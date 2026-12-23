# Tasks

## 1. Manifests

- [x] 1.1 Permit the read of the runner CronJobs
  - Verification: `$ kubectl apply --dry-run=server -f k8s/devops/roadmap-service/role.yaml`
- [x] 1.2 Put `prepare` before `agent` in the three templates
  - Verification: `$ for d in docs-audit fix-conflict infra-plan; do kubectl kustomize k8s/devops/runner-sizes/$d | yq -e '.spec.jobTemplate.spec.template.spec.initContainers[0].name == "prepare"'; done`
- [x] 1.3 Lint the manifests
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 2. Documents

- [x] 2.1 Name the CronJobs in `docs/CLUSTER.md`
  - Verification: `$ git grep -n "devops-cli-runner-docs-audit" docs/CLUSTER.md`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
- After the release: `kubectl auth can-i get` prints `yes` for each of the five CronJobs, and a push to a default branch starts a docs audit Job.
