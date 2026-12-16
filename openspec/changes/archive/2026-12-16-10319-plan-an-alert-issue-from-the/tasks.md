# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/roadmap/stage/test_roadmap_stage_plan_checks.py` for the live alert state and the quiet close: the stage input of an alert issue holds `alert.firing` true and false and the merged commits that name the alert; a quiet alert with a merged `fix` commit closes the issue as completed with its comment, writes no agent input and starts no agent; an Alertmanager request failure and an unset `roadmap.incident.alertmanager_url` end as `ci_infra` with exit 75, no agent input and no agent. Set the Alertmanager fake for the existing alert tests, and add `ALERT_BODY_10274` and `ALERT_BODY_10056` in the same incident form as `ALERT_BODY` to the Cause check test with `PLAN_10283` (the plan of #10293) and the #10283 body.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_plan_checks.py`
- [x] 1.2 Read the firing state in `prepare` and settle a quiet alert with a merged fix: add `firing` to `AlertFacts` and the Alertmanager read (with `ConfigurationError` for an unset URL) in `src/devops_cli/roadmap/stage/stage_plan_checks.py`; call the read from `_alert_of` and return `QuietAlert` in `src/devops_cli/roadmap/stage/stage_job_phases.py`; add `QuietAlert`, `StagePlan.closed`, `StageApplied.closed`, the `store.close(..., CloseReason.COMPLETED, comment=...)` settle, the plan rendering and the skipped result in `src/devops_cli/roadmap/stage/stage.py`; add the close comment messages in `src/devops_cli/lang/en/messages.py`; update the description of `roadmap.incident.alertmanager_url` in `src/devops_cli/config/settings.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage`
- [x] 1.3 Regenerate the generated documents after the message and setting-description change.
  - Verification: `$ uv run devops docs generate`

- [x] 1.4 Review fixes: a silenced or inhibited alert fires, only a merged `fix` commit that names the alert as a whole word closes the issue, the agent task says the firing state, and `SECURITY.md` records the path of the `agent` container to Alertmanager.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_plan_checks.py`

## 2. Manifests

- [x] 2.1 Add NetworkPolicy `roadmap-stage-alertmanager-egress` to `k8s/devops/networkpolicy.yaml` for pods with label `app.kubernetes.io/component: roadmap-stage`, with `policyTypes: [Egress]` and TCP 9093 to the pods with label `app.kubernetes.io/name: alertmanager` in namespace `monitoring`; update the network comment of `k8s/devops/workflowtemplate-stage.yaml` that says no egress policy selects the component `roadmap-stage`.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [x] 2.2 Render the product base and confirm that NetworkPolicy `roadmap-stage-alertmanager-egress` holds the selector, `policyTypes` and TCP 9093 rule.
  - Verification: `$ kubectl kustomize k8s/devops`
- [x] 2.3 Lint the product base.
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 3. Documents

- [x] 3.1 Update `docs/roadmap/stage.md` (the alert paragraph of `prepare`: it reads the firing state from Alertmanager into the stage input, a quiet alert with a merged commit closes the issue, and a failed Alertmanager read ends as `ci_infra`; drop the sentence that the job reads no live alert and the stage pod has no path to Alertmanager), `docs/ROADMAP_WORKFLOW.md`, and `docs/CLUSTER.md` (the intro list, the Stage Jobs Network bullet, and the Alertmanager reach of WorkflowTemplate `roadmap-stage`, with the ingress requirement of dan-petty/homelab#1575).
  - Verification: `$ uv run devops docs check`

## 4. Integration

- [x] 4.1 Run the stage test suite.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage`
- [x] 4.2 Run the repository lint target.
  - Verification: `$ make lint`

## Workflow follow-up

- The ingress policy of namespace `monitoring` in dan-petty/homelab that admits the `app.kubernetes.io/component: roadmap-stage` pod label to Alertmanager is dan-petty/homelab#1575. It merges before this change.
- Pending an agent: after the release and after dan-petty/homelab#1575 admits roadmap-stage pods to Alertmanager, with `roadmap.incident.alertmanager_url` set to the cluster Alertmanager base URL, run `uv run devops k8s probe --label app.kubernetes.io/name=devops-cli-job --label app.kubernetes.io/component=roadmap-stage --url "$(uv run devops config get roadmap.incident.alertmanager_url)/api/v2/alerts?active=true&silenced=false&inhibited=false"` earliest the day after the release and latest 14 days after the release, and post one comment with its output; the result is `status=200`.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
