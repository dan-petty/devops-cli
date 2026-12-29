# Tasks

## 1. Add the retry backoff to the 16 templates

Kind: manifests. Reads: `k8s/devops/workflowtemplate-grade-check.yaml`, `k8s/devops/workflowtemplate-outcome-fit.yaml`, `k8s/devops/workflowtemplate-project-review.yaml`, `k8s/devops/workflowtemplate-roadmap-alternatives.yaml`, `k8s/devops/workflowtemplate-roadmap-brain.yaml`, `k8s/devops/workflowtemplate-roadmap-brain-weekly.yaml`, `k8s/devops/workflowtemplate-roadmap-docs.yaml`, `k8s/devops/workflowtemplate-roadmap-intake.yaml`, `k8s/devops/workflowtemplate-roadmap-metrics.yaml`, `k8s/devops/workflowtemplate-roadmap-refine.yaml`, `k8s/devops/workflowtemplate-roadmap-resolve.yaml`, `k8s/devops/workflowtemplate-roadmap-split.yaml`, `k8s/devops/workflowtemplate-roadmap-sweep.yaml`, `k8s/devops/workflowtemplate-roadmap-task.yaml`, `k8s/devops/workflowtemplate-roadmap-usage-errors.yaml`, `k8s/devops/cronworkflow-roadmap-sweep.yaml`, `k8s/devops/configmap.yaml`, `k8s/devops/roadmap-service/admissionpolicy-workflows.yaml`. Changes: the 15 `k8s/devops/workflowtemplate-*.yaml` files above.

- [x] 1.1 Add the `backoff` block of design D1 under `retryStrategy` of the 16 templates in the 15 WorkflowTemplates: `grade-check` (`grade-check`), `outcome-fit` (`outcome-fit`), `project-review` (`due-review`), `roadmap-alternatives` (`alternatives`), `roadmap-brain` (`brain-daily`), `roadmap-brain-weekly` (`brain-weekly`), `roadmap-docs` (`run-step`), `roadmap-intake` (`intake-scoped` and `intake-batch`), `roadmap-metrics` (`metrics`), `roadmap-refine` (`refine`), `roadmap-resolve` (`resolve`), `roadmap-split` (`split`), `roadmap-sweep` (`sweep`), `roadmap-task` (`task`) and `roadmap-usage-errors` (`usage-errors`). Keep each `limit` and `expression`, and keep the 5 templates that already set `backoff` unchanged.
  - Verification: `$ kubectl kustomize k8s/devops | yq -o=json '.' | jq -s -e '[.[] | select(.kind == "WorkflowTemplate") | .spec.templates[]? | select(.retryStrategy and (.retryStrategy.backoff == null))] | length == 0'` prints `true` and exits 0 (the base prints `false` and exits 1)
  - Verification: `$ kubectl kustomize k8s/devops | yq -o=json '.' | jq -s -e '[.[] | select(.kind == "WorkflowTemplate") | .spec.templates[]? | select(.retryStrategy and ((.retryStrategy.backoff.duration // "") != "30s" or (.retryStrategy.backoff.factor // "") != "2"))] | length == 0'` prints `true` and exits 0
- [x] 1.2 Check the deadline and start interval values of design D2 against the rendered manifests and the schedule files. Change no `activeDeadlineSeconds`, CronWorkflow schedule or row interval. If a value does not fit, stop and report it with the value instead of editing a schedule or a deadline.
  - Verification: `$ kubectl kustomize k8s/devops | yq -o=json '.' | jq -s -e '[.[] | select(.kind == "WorkflowTemplate") | .metadata.name as $n | .spec as $s | .spec.templates[]? | select(.retryStrategy) | select((.retryStrategy.limit|tonumber) > 3 or $s.activeDeadlineSeconds <= 210)] | length == 0'` prints `true` and exits 0
  - Verification: `$ uv run devops k8s lint k8s/devops` exits 0 with no finding
- [x] 1.3 Run the manifest validators over the rendered base and the Argo objects.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files` exits 0 and reports no failed file
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files` exits 0 and reports no lint error
  - Verification: `$ uv run devops k8s lint k8s/devops` exits 0 with no finding

## 2. Integration checks

Kind: other. Reads: `openspec/changes/12066-wait-between-the-tries-of-a/proposal.md`, `openspec/changes/12066-wait-between-the-tries-of-a/specs/argo-workflow-templates/spec.md`. Changes: none.

- [x] 2.1 Prove that the change folder and the spec delta are valid.
  - Verification: `$ uv run devops openspec validate 12066-wait-between-the-tries-of-a --strict` exits 0 with no finding

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12066-wait-between-the-tries-of-a` after every task is ticked and the checks pass.
- Pending an agent: after the pull request merges and Argo CD syncs `k8s/devops`, at earliest 1 hour and at latest 7 days after the merge, run `kubectl -n devops get workflowtemplate -o json | jq -r '.items[] | .metadata.name as $n | .spec.templates[] | select(.retryStrategy and (.retryStrategy.backoff | not)) | "\($n)/\(.name)"'` and post its output in one comment on #12066. The command must print no line.
