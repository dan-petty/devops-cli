# Design

## Context

See `proposal.md` - Why. The rule that limits pod labels of a Service Job is one validation in `k8s/devops/roadmap-service/admissionpolicy.yaml:373-387`. Its non-scan branch admits `app.kubernetes.io/name: devops-cli-job` and refuses four component values. `outcome-fit` is not one of them: a cel-python 0.5.0 probe of the plan run evaluates the rule `True` (admitted) for a Job with `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: outcome-fit`.

The existing offline policy tests evaluate the CEL rules with `celpy` on real Job objects: `tests/k8s/test_infra_apply_access.py:62-89`, `tests/roadmap/test_roadmap_run_job.py:73-103`, and `tests/infra/test_host_keys.py:307-337`. None of them checks the component-label rule.

## Goals / Non-Goals

**Goals:**
- Refuse `app.kubernetes.io/component: outcome-fit` on a Job pod of the Service, with a refusal message that names the value.
- Name `outcome-fit-loki-egress` in the comment above the rule next to `grade-check-loki-egress`.
- Add an offline test that fails on the base and passes after the change for the `outcome-fit` Job and for a Job with no component label.

**Non-Goals:**
- Change NetworkPolicy `outcome-fit-loki-egress` or WorkflowTemplate/CronWorkflow `outcome-fit`; those pods need Loki for the legitimate scheduled run.
- Change the ingress policy of namespace `logging` in `dan-petty/homelab`; that policy is outside this repository.
- Change any code under `src/` or any document.

## Decisions

- **Add one conjunct to the existing component-label validation.** The non-scan branch at `k8s/devops/roadmap-service/admissionpolicy.yaml:381-385` becomes a chain of five `!=` comparisons, with `object.spec.template.metadata.labels["app.kubernetes.io/component"] != "outcome-fit"` added before the closing parentheses. The existing four comparisons stay. The message at `:386` adds `outcome-fit` to the list of refused values. This matches the form that added `project-review` (`git show cba5b228e`) and `grade-check` (`git show 78bb16ddd`).
- **Name `outcome-fit-loki-egress` in the comment above the rule.** The comment at `k8s/devops/roadmap-service/admissionpolicy.yaml:365-372` names `grade-check-loki-egress` and `networkpolicy-grade-check.yaml`. It adds a sentence that names `outcome-fit`, CronWorkflow `outcome-fit` and `outcome-fit-loki-egress` (`k8s/devops/networkpolicy-outcome-fit.yaml:5-22`). The comment stays above the expression.
- **Add a focused offline test file `tests/k8s/test_roadmap_service_jobs_policy_component.py`.** The test loads `roadmap-service-jobs`, evaluates all its validations with `celpy` on a real runner Job from `k8s/devops/cronjob-runner.yaml` (the pattern of `tests/k8s/test_infra_apply_access.py:41-89`), and sets the pod template labels. With `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: outcome-fit` it asserts one refusal: the component-label rule message, which names `outcome-fit`. With `app.kubernetes.io/name: devops-cli-job` and no component label it asserts no refusal. On the base the first assertion fails because the rule admits `outcome-fit`; after the change both pass.
- **Keep the spec requirement current with the manifest.** The MODIFIED requirement of `roadmap-implement-runner` names `outcome-fit` and also `roadmap-usage-errors`, which `k8s/devops/roadmap-service/admissionpolicy.yaml:385` already refuses, so the requirement describes the rule that the manifest holds.

## Risks / Trade-offs

- [The test evaluates the committed manifest and breaks when another rule changes the Job shape.] -> The test builds the real runner Job with `runner_job` and `RUNNER_SIZES[0]`, the same form as `tests/k8s/test_infra_apply_access.py:195-197`, so it follows the Job builder.
- [The comment and message become stale when another component is added.] -> The requirement and the test name the refused values, and the comment gives the reason for each value that the policy refuses.
- [The live check needs a release and Argo CD sync.] -> The check is a `Pending an agent` bullet in `tasks.md`; the offline test and `kubeconform` prove the change before merge.

## Migration Plan

Argo CD applies the changed `roadmap-service-jobs` policy and its binding with Application `devops` after the release. No data migration and no rollback step are needed: a revert of the manifest restores the old expression.

## Rejected alternatives

- **Change NetworkPolicy `outcome-fit-loki-egress` to stop admitting the label.** Rejected: WorkflowTemplate `outcome-fit` (`k8s/devops/workflowtemplate-outcome-fit.yaml:34`) and CronWorkflow `outcome-fit` (`k8s/devops/cronworkflow-outcome-fit.yaml:8`) carry the label and need Loki on TCP 3100 (`k8s/devops/networkpolicy-outcome-fit.yaml:12-22`). The guard belongs on the Service Job rule.
- **Add a second ValidatingAdmissionPolicy for `outcome-fit`.** Rejected: it repeats `matchConstraints` and `matchConditions` of `roadmap-service-jobs` (`k8s/devops/roadmap-service/admissionpolicy.yaml:45-62`) for the same `CREATE` of a Job by the same ServiceAccount, and two rules would judge one label.
- **Test only the YAML text of the policy.** Rejected: a test that asserts a string in the manifest does not evaluate the CEL expression and does not show that the rule refuses the Job. The repository pattern is to evaluate the rules with `celpy` (`tests/k8s/test_infra_apply_access.py:62-89`).
- **Rely only on the live dry run after release.** Rejected: acceptance criterion 3 of #10231 requires a test that fails on the base and passes after the change, and a live check needs the release and the cluster.
