# Proposal: #10318

## Why

AGENTS.md rule 2 says to return a leaf item that cannot be built as written. When the premise of an issue is false, the stage job still opens a plan pull request (#10318). Plan pull request #10228 states that the alert of issue #10056 no longer exists, and plans another feature.

The plan of an alert issue also starts from the issue text alone, so a plan can change the signal of an alert and not its cause (#10319).

## What Changes

- `publish` of the stage job reads the `## Feasibility` section of the proposal. A line there that finds the premise false returns the item to New with that line, and the job opens no plan pull request.
- The stage prompt tells the writer to start such a line with `**Premise false:**`.
- For an incident issue of an alert, the task of the stage agent holds the merged changes that name the alert since the issue was filed. It says that the job reads no live alert.
- `publish` refuses the plan of an alert issue that has no line `Cause:`.
- The pull request does not close #10319: the firing state of the alert is not built (see Feasibility).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/phases`: the return of a plan that finds its premise false, the alert facts in the task of the agent, and the cause of an alert plan.

## Impact

- `src/devops_cli/roadmap/stage/stage_plan_checks.py`, `stage_job_phases.py` and `stage.py`, `src/devops_cli/ai/tasks/roadmap_stage_coder.md`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/github/client.py` (`IssueView.created_at`).
- One GitHub read in `prepare` for an incident issue of an alert.
- No dependency, setting, command or manifest.

This change fits one pull request.

## Feasibility

- The premise is confirmed. `git grep -n "FalsePremise(" origin/main -- src` shows the CI job-time premise, the recorded triage rejection and the body probe, and none reads the plan. `docs/roadmap/stage.md` at the base states that a plan never returns an item.
- The fixture is the Feasibility section of plan pull request #10228. The test fails on the base: the plan is staged.
- The stage pod has no path to the Alertmanager. `k8s/devops/networkpolicy.yaml` excludes the private ranges from the egress of the pod. `k8s/devops/networkpolicy-roadmap-incident.yaml` selects only the pods `roadmap-incident` for port 9093, and says that the ingress policy of namespace `monitoring`, in the environment repository, admits that label only. So the firing state of #10319 needs new egress and a change outside this repository.

## Existing Tool Considered

No open tool reads the plan text of this job. The check is one regular expression, and the facts of an alert come from `git log --grep` and the GitHub client of the project. Cost to build: about 40,000 tokens and 1 hour. No internal code is deleted.
