# Tasks

## 1. Refuse the outcome-fit component on Service Job pods

Kind: behavior.

Reads: `k8s/devops/roadmap-service/admissionpolicy.yaml`, `k8s/devops/networkpolicy-outcome-fit.yaml`, `tests/k8s/test_infra_apply_access.py`.

Changes: `k8s/devops/roadmap-service/admissionpolicy.yaml`, `tests/k8s/test_roadmap_service_jobs_policy_component.py`.

- [x] 1.1 Add `tests/k8s/test_roadmap_service_jobs_policy_component.py`. Load `roadmap-service-jobs` from `k8s/devops/roadmap-service/admissionpolicy.yaml`, evaluate all its CEL validations with `celpy` on a real runner Job from `k8s/devops/cronjob-runner.yaml` (the helper form of `tests/k8s/test_infra_apply_access.py:62-89`), and assert that a Job whose pod template has `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: outcome-fit` gets one refusal, the component-label rule message, which names `outcome-fit`; and that a Job with `app.kubernetes.io/name: devops-cli-job` and no `app.kubernetes.io/component` label gets no refusal. Run the test on the base and confirm that the outcome-fit case fails.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_roadmap_service_jobs_policy_component.py`
- [x] 1.2 In `k8s/devops/roadmap-service/admissionpolicy.yaml:381-386`, add the conjunct `object.spec.template.metadata.labels["app.kubernetes.io/component"] != "outcome-fit"` to the component-label validation rule, and add `outcome-fit` to the message of the rule. In the comment above the rule at `:365-372`, add a sentence that names `outcome-fit`, CronWorkflow `outcome-fit`, and `outcome-fit-loki-egress` (`networkpolicy-outcome-fit.yaml`) next to `grade-check-loki-egress`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_roadmap_service_jobs_policy_component.py`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`
  - Verification: `$ git grep -n 'outcome-fit-loki-egress' k8s/devops/roadmap-service/admissionpolicy.yaml`
- [x] 1.3 Run the existing policy tests to confirm that the changed rule still admits the other Service Jobs and refuses the other component values.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_infra_apply_access.py tests/k8s/test_roadmap_service_jobs_policy_size.py tests/k8s/test_k8s_priority_classes.py tests/roadmap/test_roadmap_run_job.py`

## Workflow follow-up

- Pending an agent: after the release that holds this change reaches the cluster, create a Job manifest whose pod template sets `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: outcome-fit`, run `kubectl apply --dry-run=server --as=system:serviceaccount:devops:roadmap-service -n devops -f <job>`, and post in one comment on #10231 that the command returns `Forbidden` with the message of the `roadmap-service-jobs` component-label rule naming `outcome-fit`.
