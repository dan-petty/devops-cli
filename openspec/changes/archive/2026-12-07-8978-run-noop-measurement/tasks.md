# Tasks

## 1. Live Cluster Measurements

- [x] 1.1 Run the five `devops-cli-noop` measurements on Argo Workflows `v4.1.7` and delete temporary `WorkflowTemplate` copies
  - Verification: `kubectl get workflowtemplates -n devops`
- [x] 1.2 Post the Workflow names, times, pod image digest, and five results on #8978, verify via a second agent comment, and link the results on #6594, #4567, and #3105
  - Verification: `uv run devops gh issue view 8978 --json comments`

## 2. Documents

- [x] 2.1 Update `k8s/README.md` and `k8s/devops/workflowtemplate-devops-cli-noop.yaml` with `item-<owner>.<name>-<n>`, the five commands, and the recorded `2026-12-07` results
  - Verification: `uv run pre-commit run --files k8s/README.md k8s/devops/workflowtemplate-devops-cli-noop.yaml`
