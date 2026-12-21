# Spec Delta

## MODIFIED Requirements

### Requirement: The implement WorkflowTemplate splits phases into ordered step pods
WorkflowTemplate `roadmap-implement` SHALL run `prepare`, `agent`, and `publish` in order as separate step pods sharing one PVC (`volumeClaimGC: OnWorkflowCompletion`), retrying exit 75 up to 3 times, with item mutex `item-{{workflow.parameters.lock}}-shard-{{=asInt(workflow.parameters.item) % 16}}`, semaphore `agent`, and `automountServiceAccountToken: false`. Only `agent` SHALL read `devops-jobs-llm-key` and omit `/run/roadmap/state`; `publish` SHALL mount `run` and `state` read-only.

#### Scenario: Manifest structure and secret split
- **WHEN** `k8s/devops/workflowtemplate-roadmap-implement.yaml` is loaded and checked against `kubeconform`, `kube-linter`, and `argo-lint`
- **THEN** all three checks pass, steps run in order `prepare` -> `agent` -> `publish`, `agent` holds only `devops-jobs-llm-key`, and `agent` omits the `state` volume mount
