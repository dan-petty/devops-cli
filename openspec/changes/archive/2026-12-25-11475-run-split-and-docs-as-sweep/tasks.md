# Tasks

## 1. Send the user sweep

Kind: other.

- [x] 1.1 Add the kube-linter check `roadmap-state-user` to `.kube-linter.yaml`: a WorkflowTemplate sends an ACL user that its job can use, with the password of that user. It fails on the old manifests for `roadmap-split` and `roadmap-docs`, and for no other object
  - Verification: `$ uv run devops k8s lint k8s/devops`
- [x] 1.2 Send `sweep` with key `sweep` of Secret `valkey-roadmap-auth` in `workflowtemplate-roadmap-split.yaml` and `workflowtemplate-roadmap-docs.yaml`
  - Verification: `$ uv run devops k8s lint k8s/devops`
- [x] 1.3 Show that the listing of the project review writes no key of `valkey-roadmap`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_readers.py`

## 2. Correct the documents

Kind: other.

- [x] 2.1 Name the user of each scheduled template in `docs/CLUSTER.md`, `k8s/README.md` and the comment of `roadmap.state` in `k8s/devops/configmap.yaml`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the rollout, run `devops prometheus query 'sum by (cmd) (increase(redis_commands_rejected_calls_total{cmd=~"hset|expire|sadd|rename|set"}[1h]))'` 30 minutes after a run of CronWorkflow `roadmap-split`. The result is 0 for each command.
- Pending an agent: after the docs audit of the next Sunday, run `devops k8s logs --query '{service_name=~"roadmap-split|roadmap-docs"} |= "has no permissions to run"' --since 24h`. The result holds no line. The selector `{namespace="devops"}` does not find the lines of `roadmap-split`, so it proves nothing here.
