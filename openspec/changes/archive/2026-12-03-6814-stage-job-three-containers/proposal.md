# Proposal: #6814

## Why

CronJob `roadmap-stage` ran the stage Job in one container that holds the App key and the model key. The stage agent has a real shell since #6705, and the agent phase refuses a process that holds a GitHub credential (`_refuse_credentials`). So the Job could not run its three phases (`prepare`, `agent`, `publish`, #6813) in production, and the stage prompt and the plan gates could not move to the Coder path (#8039). The runner Job has run as three containers since #3700 (ADR 0030).

## What Changes

- `k8s/devops/cronjob-stage.yaml` runs the init containers `prepare` and `agent` and the container `publish`, with the volumes of the runner template: `run`, `state`, and the `tmp` and the `home` of each container. Only `prepare` and `publish` read the App key and the cache password, only `agent` reads the model key, `agent` mounts no `state`, and `publish` mounts `run` and `state` read only. `agent` keeps the size of the old container (250m and 1 Gi requested, 1 CPU and 2 Gi at most).
- The admission policy `roadmap-service-jobs` admits the three containers for a stage Job and pins the rules of a runner Job on the three containers for it (args, env, volumes, mounts, keys by container). The one-container stage shape passes only on an `UPDATE`, so a Job of the old template keeps working while the Service patches or deletes it.
- `podFailurePolicy` of the template no longer names a container: exit 75 of any container runs the pod again.
- The Service reads the log of a stage pod by the shape of the pod (`log_tail` takes the only container, or the one that runs, or the one that ended the pod).
- The result lines of the stage Job come from `prepare` and `publish` now, so the selectors of the grade report, the plan outcome and the dashboard `Roadmap Job Success` add those two containers.

## Capabilities

### Modified Capabilities

- `roadmap-stage/job`: the template, the Job of an item and the selector of the grades.
- `roadmap-job-grades`: the selector of the result lines.
- `roadmap-implement-runner`: the policy rule for the containers of a stage Job.

## Impact

- The stage Job runs the phased code that #6705 and #6813 made, in three containers. The legacy single process (`run_stage_job`) stays for a Job that a person starts with `--phase all`; #8039 removes the legacy planner.
- The policy is the order of the sync: Argo CD applies it first (wave -1), so for a short time a create of a one-container stage Job is refused until the CronJob of this change syncs. The Service retries at its next round.
- The pod uses more `emptyDir` space (`run` 4 Gi, two homes of 1 Gi and 2 Gi) than the 5 Gi of the old template.

## Feasibility

- The live runner image of CronJob `roadmap-stage` is `v0.270.8`, which holds `stage_job_phases.py` and the `--phase` option (checked with `git show v0.270.8:...`), so the prerequisite of the issue (a release that holds #6813) is met.
- `kubectl apply --dry-run=server` accepts the rendered CronJob and the policy: the API server compiled each CEL expression.
- The checks of the deleted `tests/gate/k8s_checks/job_admission_policy.py` (153 cases, recovered from history into a scratch folder, not committed) pass for every runner case and for the new stage shape, and 8 added cases refuse an App key on `agent`, the model key on `publish`, a wrong token repository on `agent`, a `state` mount on `agent`, `--phase all`, and a larger `agent`.

## Existing Tool Considered

Kubernetes `ValidatingAdmissionPolicy` and the runner template already hold the pattern; the change copies it for the stage template and adds no tool. Cost of the alternative (a second policy for stage Jobs): a second copy of about 20 rules.
