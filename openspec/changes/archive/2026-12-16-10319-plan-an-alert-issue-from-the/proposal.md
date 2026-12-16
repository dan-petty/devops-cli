# Proposal: #10319 plan an alert issue from the live alert and its cause

## Why

The stage plans an alert issue from the issue text alone. Plan #10293 (issue #10283, `GitHubSettingsDriftFailed`) would end a drifted run `Succeeded` with a log line, and no automatic apply exists, so no alert would report the drift. Plan #10291 (issue #10274, `KubePodPhaseFailed`) would delete each failed project-review pod at once with pod GC on completion, while the alert asks the reader to read that pod first. Issue #10056 asked for a fix of an alert that #10066 had replaced.

#10331, the pull request of #10318, adds the merged changes that name an alert and the check that an alert plan names its `Cause:`. It left the firing state of the alert out: the stage pod has no egress to Alertmanager, and the ingress policy of namespace `monitoring` in dan-petty/homelab admits only the `roadmap-incident` pod label. This change adds the stage egress rule, reads the live alert in `prepare`, closes a quiet alert issue that has a merged fix, and adds the #10274 and #10056 fixtures to the Cause check test.

## What Changes

- `prepare` reads the firing state of an alert issue from Alertmanager with `fetch_alertmanager_alerts`, silenced and inhibited alerts included, and writes it to the stage input with the merged commits that name the alert. The task of the agent says the firing state.
- An unreachable Alertmanager, or an unset `roadmap.incident.alertmanager_url`, ends the run as `ci_infra`, with no agent input and no agent.
- A quiet alert with a merged `fix` commit that names it since the issue was filed closes the issue as completed with a comment; the stage writes no agent input and starts no agent.
- `k8s/devops/networkpolicy.yaml` adds NetworkPolicy `roadmap-stage-alertmanager-egress`: TCP 9093 to the Alertmanager pods of namespace `monitoring` for pods with the label `app.kubernetes.io/component: roadmap-stage`.
- The Cause check test uses the plan of #10293 and alert issue bodies in the same form for #10283, #10274 and #10056, and refuses each plan without a `Cause:` line.
- The stage documents, the cluster document and the description of `roadmap.incident.alertmanager_url` state the new read and the egress path.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/phases`: the stage input and the agent task of an alert issue hold the live firing state; Alertmanager read failure ends as `ci_infra`; a quiet alert with a merged fix closes the issue; the Cause check test uses the three fixtures.
- `k8s-network-policies`: policy `roadmap-stage-alertmanager-egress` admits TCP 9093 to Alertmanager for the stage pods; `docs/CLUSTER.md` names it; a pending agent probe checks the live path after the release.

## Impact

- Code: `src/devops_cli/roadmap/incident.py`, `src/devops_cli/roadmap/stage/stage_plan_checks.py`, `src/devops_cli/roadmap/stage/stage_job_phases.py`, `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/config/settings.py`.
- Tests: `tests/roadmap/stage/test_roadmap_stage_plan_checks.py`.
- Manifests: `k8s/devops/networkpolicy.yaml`, the network comment of `k8s/devops/workflowtemplate-stage.yaml`.
- Documents: `SECURITY.md`, `docs/CLUSTER.md`, `docs/roadmap/stage.md`, `docs/ROADMAP_WORKFLOW.md`, and the generated `docs/ENV_VARS.md` and `docs/CONFIGURATION.md`.
- One alert issue in `prepare` makes one call of `fetch_alertmanager_alerts`: one HTTP GET with the 60 s Alertmanager timeout. No new dependency, command, config key or migration.
- Security: the 3 phases of a stage Job run in one pod, so the `agent` container, which runs model commands, also reaches the Alertmanager API, which takes writes (silences, alerts) with no credential. `SECURITY.md` records this in the row of the stage `agent` container.
- Runtime: dan-petty/homelab#1575 admits the stage pod label to Alertmanager in namespace `monitoring` and merges before this change. Without it, every alert issue ends `ci_infra` and waits for its retry.
- Rollback: revert the commit. The stage stops reading Alertmanager, and alert issues plan as #10318 leaves them. No data or state change.
- It fits one pull request. It starts implementation after #10318 (pull request #10331) merges and archives, because it builds on the alert facts, the alert task and the Cause check that change adds.

## Existing Tool Considered

The alternatives check of 2026-12-16 ran 7 searches and found no open, maintained tool or library that plans an alert issue from the live alert and its cause. The need is logic of the project's own roadmap stage, and the reply says #10331 built only a part. The project builds the code itself. The written cost is about 15,000 tokens to build, keep and fix the code, and about 2 days of elapsed time. No internal code is deleted.

## Feasibility

- The premise of the issue holds on the base: `git grep -n "Cause:" origin/main -- src/devops_cli/roadmap/stage/` prints nothing, and `git grep -n "This Job reads no live alert" origin/fix/10318-stage-plan-premise-checks -- src/` prints `src/devops_cli/lang/en/messages.py:4181`. The branch of PR #10331 adds `AlertFacts` with `name`, `filed` and `changes` at `src/devops_cli/roadmap/stage/stage_plan_checks.py:89` and `cause_findings` at line 273, and leaves out the firing state. The issue index of the snapshot records #10318 as status `in-progress` and pull request #10331 as open in `pulls.json`.
- `fetch_alertmanager_state` at `src/devops_cli/roadmap/incident.py:355` reads `/api/v2/alerts` with `active=true`, `silenced=false` and `inhibited=false`, then the silences, and raises `ServiceRequestError` on a failed request through `_read_alertmanager_json` at line 326. The setting `roadmap.incident.alertmanager_url` is declared at `src/devops_cli/config/settings.py:2331` and set at `k8s/devops/configmap.yaml:323`. Its default is `None`, and the function calls `base_url.rstrip("/")` at line 360, so the plan names an unset URL case.
- `prepare_stage_job` catches `DevOpsCLIError` at `src/devops_cli/roadmap/stage/stage_job_phases.py:557` and returns `stage_error_end(...)`; `src/devops_cli/roadmap/failure.py:202` maps `DevOpsCLIError` to `CI_INFRA`, and line 169 maps `CI_INFRA` to `RETRY`. The stage run therefore exits 75 with no agent input, and `ACTION_BY_CLASS` waits before the retry. The prepare token has `issues: write` at `src/devops_cli/config/constants.py:1799`, so `store.close` can comment and close the issue.
- The network path is missing. `kubectl kustomize k8s/devops` renders 31 NetworkPolicies, 0 of them select the label `app.kubernetes.io/component: roadmap-stage`, and 2 admit TCP 9093: `project-review` and `roadmap-incident-egress`. `k8s/devops/networkpolicy.yaml` admits no 9093 and excludes the private ranges from its HTTPS egress. `k8s/devops/networkpolicy-roadmap-incident.yaml:5` says the ingress policy of namespace `monitoring` in dan-petty/homelab admits only the `roadmap-incident` pod label on TCP 9093. The egress rule alone is not enough; the issue moved the homelab ingress change to dan-petty/homelab#1575, whose state is not in this repository and is not read here.
- The failing test exists in the plan: `AlertFacts` on the #10331 branch has no `firing` field at `src/devops_cli/roadmap/stage/stage_plan_checks.py:89`, so a test that asserts `inputs.alert.firing is True` fails on the base after #10331, and on `origin/main` where `AlertFacts` is absent.
- The three fixture issues exist in the snapshot: #10283, #10274 and #10056. Each snapshot body stops at 1,500 characters and does not reach the incident marker comments, so the #10274 and #10056 fixtures take the incident header and `Labels:` line of each body and add the two markers of the existing #10283 test body. The plan counts three fixtures, one body per issue, against the two plans without `Cause:` and with an unknown `Cause:`. The snapshot holds 8 issue records of which 3 are these fixtures, and no tool of the plan run counts the open alert issues whose bodies are truncated; that count is unverified, and the census is the verification of the first task group.
