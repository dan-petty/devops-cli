# Tasks

## 1. Set the release digest on each template image

Kind: other. Reads: `tests/gate/k8s_checks/telemetry_resource.py`. Changes: `tests/gate/k8s_render.py`, `tests/gate/k8s_checks/devops_runtime.py`, `k8s/devops/kustomization.yaml`, `k8s/devops/kustomizeconfig.yaml`.

- [x] 1.1 Move `_containers` of `tests/gate/k8s_checks/telemetry_resource.py` to `tests/gate/k8s_render.py` as `pod_containers`. In the digest check of `tests/gate/k8s_checks/devops_runtime.py`, read the containers of each WorkflowTemplate too, and expect the digest on the templates `ingest`, `drift` and `version`
  - Verification: `$ uv run devops ci --check --only k8s` fails on the untagged runner image of WorkflowTemplate `infra-drift`
- [x] 1.2 Add `k8s/devops/kustomizeconfig.yaml` with the fieldSpec `spec/templates[]/container/image` of kind `WorkflowTemplate`, and name it in `configurations` of `k8s/devops/kustomization.yaml`
  - Verification: `$ uv run devops ci --check --only k8s` passes the digest check

## 2. Add the no-op template

Kind: other. Reads: `k8s/devops/workflowtemplate-rag-ingest.yaml`. Changes: `tests/gate/k8s_checks/argo_workflows.py`, `tests/gate/k8s_checks/telemetry_resource.py`, `k8s/devops/workflowtemplate-devops-cli-noop.yaml`, `k8s/devops/kustomization.yaml`.

- [x] 2.1 Add the check `check_the_noop_template_mounts_no_token_and_locks_the_mutex_of_its_item` to `tests/gate/k8s_checks/argo_workflows.py`, and add the container `version` of `devops-cli-noop` to the expected map of `tests/gate/k8s_checks/telemetry_resource.py`
  - Verification: `$ uv run devops ci --check --only k8s` fails, because the render holds no `devops-cli-noop`
- [x] 2.2 Add `k8s/devops/workflowtemplate-devops-cli-noop.yaml` with `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor`, the item mutex, the step `version` and the suspend step `hold`, and list it in `k8s/devops/kustomization.yaml`
  - Verification: `$ uv run devops ci --check --only k8s,kube-linter` passes

## 3. Fire RagIngestBehind on a missing series

Kind: other. Reads: `tests/fixtures/prometheus_rules/llm_gateway_tests.yaml`. Changes: `tests/fixtures/prometheus_rules/rag_ingest_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`, `k8s/devops/monitoring/prometheus-rules-values.yaml`.

- [x] 3.1 Add `tests/fixtures/prometheus_rules/rag_ingest_tests.yaml` with a case with no series, a case with a stale success and a case with a recent success. Run it in `test_promtool_accepts_every_alert_rule` through `PROMTOOL_UNIT_TESTS`, and add it to `RULE_GROUP_TESTS`
  - Verification: `$ uv run devops ci test tests/prometheus/test_k8s_monitoring_alerting.py` fails on the case with no series
- [x] 3.2 Add the branch `or absent(devops_cli_rag_ingest_last_success_timestamp_seconds)` to `RagIngestBehind`, and make its annotations name the repository or the missing series
  - Verification: `$ uv run devops ci test tests/prometheus/test_k8s_monitoring_alerting.py` passes

## 4. Name the no-op check in the documents

Kind: other. Reads: `k8s/devops/workflowtemplate-devops-cli-noop.yaml`. Changes: `k8s/README.md`.

- [x] 4.1 In `k8s/README.md`, add the fieldSpec to the section Argo Workflows, add its section Measurement with `devops-cli-noop` and the results of the person, add the missing series to the row `RagIngestBehind` of Alerting, and add the two new files to Directory Structure
  - Verification: `$ uv run devops ci docs` passes

## Workflow follow-up

- Pending a person: after this change releases and Argo CD syncs Application `devops`, run the commands of the section Measurement of `k8s/README.md`. Record the Workflow names and times, the 401 or 403 answer, the deadline and restart answers and the template spec of a queued Workflow in a comment on #4566.
