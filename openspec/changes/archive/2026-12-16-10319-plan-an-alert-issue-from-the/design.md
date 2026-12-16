# Design: #10319 plan an alert issue from the live alert and its cause

## Context

Pull request #10331 (#10318) added the alert facts, the alert task and the cause check of the stage job. It left the firing state out, because the stage pod had no path to Alertmanager. This change adds the path and the read, and modifies the requirement of the alert task.

The code this change builds on:

- `fetch_alertmanager_state(base_url, *, timeout=...)` at `src/devops_cli/roadmap/incident.py:355` reads `/api/v2/alerts?active=true&silenced=false&inhibited=false` and raises `ServiceRequestError` through `_read_alertmanager_json` at line 326. It calls `base_url.rstrip("/")` at line 360.
- `roadmap.incident.alertmanager_url` is declared at `src/devops_cli/config/settings.py:2331` with default `None`, and the cluster ConfigMap sets it at `k8s/devops/configmap.yaml:323`.
- `prepare_stage_job` catches `DevOpsCLIError` at `src/devops_cli/roadmap/stage/stage_job_phases.py:557` and returns `stage_error_end(...)`; `src/devops_cli/roadmap/failure.py:202` maps it to `CI_INFRA`, and line 169 maps `CI_INFRA` to `RETRY`, so the stage run exits 75 with no agent. The prepare token has `issues: write` at `src/devops_cli/config/constants.py:1799`, so `store.close` (`src/devops_cli/roadmap/stores/store.py:1839`) can comment and close an issue.
- The stages of the quiet close already exist: `StageWriter._settle` settles a `PlanResult` with no agent, and `_with_result` in `stage_job_phases.py` puts the result in `StagePlan`. `StagePlan`, `StageApplied`, `stage_results`, `skipped_reasons` and `render_stage_plan` are in `src/devops_cli/roadmap/stage/stage.py`.

The live path is not there. `kubectl kustomize k8s/devops` renders 31 NetworkPolicies; 0 select `app.kubernetes.io/component: roadmap-stage`; 2 admit TCP 9093, `project-review` and `roadmap-incident-egress`. `k8s/devops/networkpolicy.yaml` excludes the private ranges from its HTTPS egress and admits no 9093. `k8s/devops/networkpolicy-roadmap-incident.yaml:5` records that the ingress policy of namespace `monitoring` in dan-petty/homelab admits only the `roadmap-incident` pod label. The issue moved the homelab ingress change to dan-petty/homelab#1575, which is not readable from this repository and is not read here.

## Goals / Non-Goals

Goals:

- The stage input of an alert issue holds the firing state and the merged commits that name the alert.
- An unreadable firing state ends as `ci_infra` with no agent input and no agent.
- A quiet alert with a merged `fix` commit since filing closes the issue as completed with no agent input and no plan.
- The network policy admits TCP 9093 to Alertmanager for the stage pods, and a post-release agent probe proves the path.
- The Cause check test uses the #10283, #10274 and #10056 alert fixtures with the plan of #10293.

Non-Goals:

- Changing the ingress policy of namespace `monitoring` in dan-petty/homelab; that is dan-petty/homelab#1575.
- Reading Prometheus, or changing the alert incident job or the silences logic.
- Changing the cause check rules that #10318 adds, except adding the two fixtures.
- Returning an alert issue to New or closing a firing alert issue.

## Decisions

### Read the firing state in `_alert_of` with `fetch_alertmanager_alerts`

`_alert_of` calls `alert_firing` with `load_settings().roadmap.incident.alertmanager_url`. It reads `GET /api/v2/alerts` with no filter through `fetch_alertmanager_alerts` of `src/devops_cli/roadmap/incident.py` and the 60 s constant `CONST_ROADMAP_INCIDENT_ALERTMANAGER_TIMEOUT_SECONDS`. The firing state is `True` when an alert has `labels["alertname"]` equal to the alert name. With no filter, Alertmanager lists silenced and inhibited alerts too. They fire: a silence hides the signal and leaves the cause, and a close on a silence repeats the defect of the issue. `fetch_alertmanager_state`, which the incident job uses, calls the same function with `silenced=false` and `inhibited=false`.

An alert that is not in the list is quiet only when the list holds `Watchdog`, the alert that fires at all times. An empty list, as after a restart of Alertmanager or while Prometheus sends nothing, ends as `ci_infra`. So does a reply that is not JSON.

The read is in `prepare` and not in `stage_task`: `stage_task` is a pure function of the agent inputs.

When the URL is unset, `alert_firing` raises `ConfigurationError` naming `roadmap.incident.alertmanager_url` before the call. `ConfigurationError` is a `DevOpsCLIError`, so the run ends in the same `ci_infra` path as `ServiceRequestError`.

### Holds the firing state in `AlertFacts`

`AlertFacts` at `src/devops_cli/roadmap/stage/stage_plan_checks.py:89` gains `firing: bool`. The stage input at `work/input.json` then holds the firing state next to the name, filing time and merged commits, and the quiet close uses it in `prepare`. #10318 (pull request #10331) is merged, so this change modifies its requirement: the task says that Alertmanager reported the alert as firing or as not firing, and no longer says that the job reads no live alert.

### Close a quiet alert with a merged fix in `prepare`

`_alert_of` in `stage_job_phases.py` returns a new `PlanResult` named `QuietAlert` when the alert does not fire and `merged_fixes` finds a commit of the Conventional Commit type `fix` (`CONST_DEFECT_TITLE_PATTERN`) among the merged changes. The job also closes no issue that a person reopened (`state_reason` `reopened`), and no issue whose body does not start with the heading of the incident job, because such a body quotes an incident. A plan commit such as `docs(spec): plan #10284 warning alert KubePodNotReady` names an alert and fixes nothing. `QuietAlert` in `stage.py` carries the target, alert name and merged fixes as plain fields. `_Prepare.run` settles it with `writer.settle`, and returns before writing `input.json` or starting the agent. `StageWriter._settle` handles `QuietAlert` by calling `store.close(item.number, CloseReason.COMPLETED, comment=...)` with a masked comment that names the alert, says it is not firing, and lists the merged commits since filing. The comment uses `CONST_ROADMAP_STAGE_COMMENT_MARKER` like the premise comment, and `mask_secrets` like the plan findings. `StageApplied.closed` and `StagePlan.closed` hold the result; `_with_result` puts it in the plan; `stage_results` maps it to `StageResult.SKIPPED`; `render_stage_plan` lists it.

Rationale: `prepare` already holds both facts, and the settle path writes no agent input and starts no agent.

The firing read happens before the quiet close test, so an unreachable Alertmanager never closes an issue. A quiet alert with no merged fix still goes to the agent with `firing: false` in the input. The incident job dedupes against open issues only, so it files a new issue when a closed alert fires again.

### Add the egress policy in `k8s/devops/networkpolicy.yaml`

Add a NetworkPolicy document `roadmap-stage-alertmanager-egress` in `k8s/devops/networkpolicy.yaml`, beside the per-component policies already in that file. Its `podSelector` matches `app.kubernetes.io/component: roadmap-stage`, `policyTypes` is `[Egress]`, and one egress rule goes to namespace `monitoring` with podSelector `app.kubernetes.io/name: alertmanager` on TCP 9093, in the shape of `roadmap-incident-egress` (`k8s/devops/networkpolicy-roadmap-incident.yaml:21-30`). NetworkPolicies are additive, so the pod keeps the egress of `devops-default-perimeter-egress`. The comment of `k8s/devops/workflowtemplate-stage.yaml` at lines 25-31 that says no egress policy selects the component roadmap-stage is updated, and `docs/CLUSTER.md` names the path.

dan-petty/homelab#1575 adds the ingress rule for the stage pod label and merges before this change. Either rule alone admits nothing.

The 3 phases of the stage Job are containers of one pod, and a NetworkPolicy selects no single container. So the `agent` container, which runs model commands, also reaches the Alertmanager API, which takes writes (silences, alerts) with no credential. `SECURITY.md` records this exposure, and the merge of this change accepts it. `project-review` already has the same path.

### Extend the Cause check test with the three fixtures

`tests/roadmap/stage/test_roadmap_stage_plan_checks.py` keeps `ALERT_BODY` for #10283 and `PLAN_10283` (the plan of #10293) and adds `ALERT_BODY_10274` and `ALERT_BODY_10056`. Each body uses the incident header and `Labels:` line of its issue and the same two incident marker comments as `ALERT_BODY`, so `alert_name` reads `KubePodPhaseFailed` and `RoadmapServiceRoundsTicket3d`. The snapshot bodies stop at 1,500 characters before the markers; the fixtures take the header and label line from the snapshot and add the markers in the same form. The no-`Cause:` test is parametrized over the three bodies and over the plan without a `Cause:` line and with `Cause: unknown`, and expects the refusal of each.

### Post-release agent probe

The egress rule and the homelab ingress policy can only be checked live. The task list names a `Pending an agent` check: `uv run devops k8s probe` with the labels `app.kubernetes.io/name=devops-cli-job` and `app.kubernetes.io/component=roadmap-stage` and the URL built from `roadmap.incident.alertmanager_url` plus `/api/v2/alerts?active=true&silenced=false&inhibited=false`, run earliest the day after the release and latest 14 days after it, and after dan-petty/homelab#1575 admits the stage pod label. The result is `status=200`.

## Rejected alternatives

- **Plan without the live firing state, or read Prometheus instead of Alertmanager.** `src/devops_cli/roadmap/incident.py:355-366` is the project's Alertmanager read and filters `active=true`, `silenced=false` and `inhibited=false`; Prometheus holds raw series, not the alert firing state. Planning from the issue text alone is the actual behavior that the issue names.
- **Call `fetch_alertmanager_state`.** Its query sets `silenced=false` and `inhibited=false`, so a silenced alert reads as quiet and a merged fix closes its issue. It also reads the silences, which the stage does not use. `fetch_alertmanager_alerts` shares its error mapping through `_read_alertmanager_json`.
- **Read Prometheus, which holds the firing state without silences.** The live Prometheus runs with `--web.enable-lifecycle` and `--web.enable-remote-write-receiver`, so TCP 9090 gives the pod writes too.
- **Put `firing` in a separate top-level field of `StageAgentInput`.** On the branch of #10331, `StageAgentInput` holds the alert in one `AlertFacts` field at `src/devops_cli/roadmap/stage/stage_job_phases.py:242`, and `stage_task` reads `inputs.alert.changes` at line 658; a second field splits the alert facts.
- **Close a quiet alert with a merged fix in `publish`.** `StageWriter._settle` at `src/devops_cli/roadmap/stage/stage.py:2047` is the no-agent settle point used by `prepare`; `publish` runs after the agent outcome exists, so it would start an agent for an item that needs no plan.
- **Return the item to New as a false premise.** `FalsePremise` at `src/devops_cli/roadmap/stage/stage.py:782` returns the item to New, the behavior #10318 builds, while the issue asks that a quiet alert with a merged fix closes the issue; `store.close` at `src/devops_cli/roadmap/stores/store.py:1839` closes with a reason and a comment.
- **Add TCP 9093 to `devops-default-perimeter-egress`.** That policy selects every pod of namespace `devops` except the four labels at `k8s/devops/networkpolicy.yaml:36-43`; `kubectl kustomize k8s/devops` rendered 31 NetworkPolicies and 0 selecting component `roadmap-stage`, so a dedicated policy is the least that reaches only the stage pods.
- **Put the stage policy in `networkpolicy-roadmap-incident.yaml`.** Its object selects `app.kubernetes.io/name: roadmap-incident` at `k8s/devops/networkpolicy-roadmap-incident.yaml:15-17`, so a stage pod rule cannot join that object.
- **A single synthetic alert body for the Cause check test.** The issue names 3 fixtures: #10283, #10274 and #10056. The snapshot bodies of #10274 and #10056 stop at 1,500 characters and hold no incident marker, so the two fixtures take their header and `Labels:` line and reuse the markers of `ALERT_BODY`.
- **Copy the full snapshot bodies for #10274 and #10056.** Both snapshot bodies stop at 1,500 characters before the incident marker, so `alert_name` at `src/devops_cli/roadmap/stage/stage_plan_checks.py:100` would return `None` and the cause check at line 273 would not treat the fixture as an alert issue.

## Risks / Trade-offs

- Every alert issue fails as `ci_infra` while the homelab ingress policy admits no stage pod label. That is a release-ordering risk; the migration plan holds the release until homelab#1575 lands.
- The `agent` container can write to the Alertmanager API. `SECURITY.md` records it.
- A failing Alertmanager can delay `prepare` by one 60 s timeout per alert issue. The retry class already waits after `ci_infra`.
- A `fix` commit that names a general alert such as `KubePodPhaseFailed` for another workload closes a quiet issue of that alert. The incident job files a new issue when the alert fires again.
- If the issue has no filing time, `alert_facts` passes no `--since` and lists every commit of the branch that names the alert; the quiet close then accepts any such `fix` commit.

## Migration Plan

1. Merge #10331, the pull request of #10318, and let its change archive; then implement this change.
2. Merge dan-petty/homelab#1575, so the Alertmanager ingress in namespace `monitoring` admits the `app.kubernetes.io/component: roadmap-stage` pod label on TCP 9093.
3. Merge and release this change.
4. An agent runs the post-release probe earliest the day after the release and latest 14 days after it, and posts one comment with `status=200`.

Rollback: revert the commit. The stage stops reading Alertmanager, the egress policy is removed, and alert issues plan as #10318 leaves them. No data migration and no stored state change; the egress rule and the read ship in one release.

## Open Questions

None.
