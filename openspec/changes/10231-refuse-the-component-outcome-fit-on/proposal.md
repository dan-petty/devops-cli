# Proposal: refuse the outcome-fit component on Service Jobs (#10231)

## Why

The ValidatingAdmissionPolicy `roadmap-service-jobs` (`k8s/devops/roadmap-service/admissionpolicy.yaml`) refuses four component values on a Job pod of the roadmap Service: `roadmap-stage`, `project-review`, `grade-check` and `roadmap-usage-errors`. It does not refuse `outcome-fit`. NetworkPolicy `outcome-fit-loki-egress` (`k8s/devops/networkpolicy-outcome-fit.yaml`) admits egress from each pod with `app.kubernetes.io/component: outcome-fit` to TCP 3100 of namespace `logging`. Loki has auth disabled, and `dan-petty/homelab#1478` adds the ingress peer with the labels `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: outcome-fit` in namespace `devops`. After that change, a Job that the Service creates with those two labels can read each log of the cluster (#10231).

## What Changes

- Extend the component-label validation rule of `roadmap-service-jobs` in `k8s/devops/roadmap-service/admissionpolicy.yaml` to refuse `app.kubernetes.io/component: outcome-fit` on a Job pod of the Service, and name `outcome-fit` in its refusal message.
- Update the comment above the rule to name `outcome-fit-loki-egress` next to `grade-check-loki-egress`, and give the reason: CronWorkflow `outcome-fit` carries the label and the NetworkPolicy admits it to Loki.
- Add the offline CEL policy test `tests/k8s/test_roadmap_service_jobs_policy_component.py`. It evaluates `roadmap-service-jobs` on a runner Job of the Service with the labels `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: outcome-fit` (refused, message names `outcome-fit`) and on a runner Job with `devops-cli-job` and no component label (admitted). The test fails on the base and passes after the manifest change.
- The change changes a manifest and the refusal behavior of the API server, so it carries a spec delta. The MODIFIED requirement of `roadmap-implement-runner` also names `roadmap-usage-errors`, which the policy already refuses, so the requirement matches the manifest.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-runner`: the requirement "The policy keeps a Job of the Service from reaching beyond its pod" adds `outcome-fit` to the refused component values, names `roadmap-usage-errors` that the policy already refuses, and adds scenarios for the outcome-fit refusal, the no-component admission, the manifest validation and the live refusal after release.

## Impact

- Manifest: `k8s/devops/roadmap-service/admissionpolicy.yaml`.
- Test: `tests/k8s/test_roadmap_service_jobs_policy_component.py`.
- No code under `src/`, no dependency, no setting, no document. `docs/CLUSTER.md:9` already names the outcome-fit pods as Loki readers through their egress rule.
- Live cluster: Argo CD syncs the changed policy with Application `devops` after the release, so the API server refuses the `outcome-fit` label on a Service Job.

Fits one pull request.

## Feasibility

Confirmed against this checkout at cel-python 0.5.0, kubectl client v1.37.4 and Kustomize v5.8.1.

- The rule is at `k8s/devops/roadmap-service/admissionpolicy.yaml:373-387`; its comment is at `:365-372`. The expression holds 4 component-label comparisons (`!= "roadmap-stage"`, `!= "project-review"`, `!= "grade-check"`, `!= "roadmap-usage-errors"`): a probe of the plan run counts 4 with `re.findall` on the expression.
- A probe of the plan run loads the policy and evaluates that validation with cel-python 0.5.0 on a Job with `app.kubernetes.io/name: devops-cli-job`. It prints `outcome-fit True` (admitted), `None True` (admitted), and `roadmap-stage False`, `project-review False`, `grade-check False`, `roadmap-usage-errors False` (refused). The premise holds: the base admits `outcome-fit`.
- The set is the five component values of the rule after the change: `roadmap-stage`, `project-review`, `grade-check`, `roadmap-usage-errors` and `outcome-fit`. All five are refused; no member is removed or allowlisted.
- `k8s/devops/networkpolicy-outcome-fit.yaml:5-22` selects `app.kubernetes.io/component: outcome-fit` and admits TCP 3100 to namespace `logging`. `k8s/devops/workflowtemplate-outcome-fit.yaml:34` and `k8s/devops/cronworkflow-outcome-fit.yaml:8` carry `app.kubernetes.io/component: outcome-fit` for the legitimate Workflow pod.
- `k8s/devops/roadmap-service/admissionpolicy.yaml:386` holds the current message. It names `roadmap-stage, project-review, grade-check, or roadmap-usage-errors` and does not name `outcome-fit`.
- The baseline policy tests pass: `uv run pytest -q tests/k8s/test_infra_apply_access.py tests/k8s/test_roadmap_service_jobs_policy_size.py tests/k8s/test_k8s_priority_classes.py -n 4` prints `23 passed`.
- The homelab side of the premise (Loki auth disabled and `dan-petty/homelab#1478` ingress peer) is outside this repository and was not checked. The repository side alone shows the gap: `outcome-fit-loki-egress` admits egress to Loki for a label that the policy admits on a Service Job.

## Existing Tool Considered

The alternatives check in the issue records verdict `none` and no tool. The repository already uses the open Kubernetes ValidatingAdmissionPolicy with standard CEL for this rule, and the offline test uses the existing `celpy` test dependency (`tests/k8s/test_infra_apply_access.py:62-89`). The change builds no product code and adds no dependency: it adds one conjunct to the existing rule, updates its comment and message, and adds one offline test. The cost to build, keep and fix is 0 tokens and 0 minutes of product code. It deletes no internal code.
