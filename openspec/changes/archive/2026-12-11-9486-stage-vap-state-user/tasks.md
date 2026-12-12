# Tasks

## 1. Admission policy (manifest)

- [x] 1.1 In the stage rule of `k8s/devops/roadmap-service/admissionpolicy.yaml`, admit `DEVOPS_CLI_ROADMAP_STATE_USER` only with the value `sweep` on `prepare` and `publish`, and update the rule comment, the rule message and the policy header.
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 2. Documents

- [x] 2.1 In `docs/CLUSTER.md` (Stage Jobs, Admission policy), name the roadmap state user that the stage rule admits.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- #9493 adds a check that applies the policy to the Jobs of CronJobs `devops-cli-runner` and `roadmap-stage`. This change adds no such check.
- Pending a person: the owner approves the change of the allow list of `roadmap-service-jobs` before the merge, because it changes a security check.
- Pending an agent: after the Argo CD sync, `kubectl -n devops get jobs -l app.kubernetes.io/component=roadmap-stage -o name` lists at least 1 stage Job, and `kubectl -n devops logs deploy/roadmap-service --since=1h` has no new line with "A stage Job sets only". The review agent posts both results in one comment on the item.
