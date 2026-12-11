# Proposal: #9486

## Why
The ValidatingAdmissionPolicy `roadmap-service-jobs` refuses each stage Job that the Service makes (#9486). #9397 added the plain env `DEVOPS_CLI_ROADMAP_STATE_USER=sweep` to the containers `prepare` and `publish` of CronJob `roadmap-stage`, and added the name to the plain-env list of a runner Job. It did not add the name to the plain-env list of a stage Job. So the stage rule refuses each CREATE with the message "A stage Job sets only the plain env values of CronJob roadmap-stage and of the Service". The requirement "The admission policy admits a stage Job of the Service with its own rules" of `roadmap-stage/job` says that no rule refuses the Job of the template. Now one rule refuses it.

## What Changes
- The stage rule of `k8s/devops/roadmap-service/admissionpolicy.yaml` admits the plain env `DEVOPS_CLI_ROADMAP_STATE_USER` only with the value `sweep` and only on `prepare` and `publish`. These are the value and the containers of `cronjob-stage.yaml`. The rule comment, the rule message and the header of the policy say the same.
- `docs/CLUSTER.md` (Stage Jobs, Admission policy) names the user and its limits.
- The change loosens an admission allow list, which is a security check. The owner approves it before the merge.
- The policy is a manifest, and the Service observes its result, so the change has a spec delta.
- The change fits one pull request.

## Capabilities

### Modified Capabilities
- `roadmap-stage/job`: the stage rule admits the roadmap state user `sweep` on `prepare` and `publish`, and refuses another value or another container.

## Impact
- **Service**: after the Argo CD sync (sync wave `-1`), the Service can make stage Jobs again. No stage Job ran after the Service read the sentinel of #9468 again.
- **Security**: the stage rule admits one more plain name. The pin is narrower than the rule of a runner Job, which admits the name with any value on each container.
- **Code**: no change under `src/`.

## Feasibility
- The Service log gives the refusal of Job `devops-cli-stage-homelab-1299-*` at 22:49:15Z, 22:49:49Z, 23:04:00Z and later on 2026-12-11 (issue #9486). The live policy is equal to `origin/main`.
- The stage code reads the env: `stage_job_phases.py:496` (`prepare`) and `:1206` (`publish`) call `install_shared_windows`, and its client sends `roadmap.state.username`, the setting of `DEVOPS_CLI_ROADMAP_STATE_USER` (`docs/ENV_VARS.md:333`). ConfigMap `devops-cli-config` sets `username: router` for the Service pod and says that a Job sets its user in its template (`k8s/devops/configmap.yaml:200-206`). So the Job needs the env, and the fix is in the policy.
- A scratch check built the stage Job with `build_job` and `stage_job_env` from `cronjob-stage.yaml`, as `stage_submit._submit` does, and applied the plain-env list and the pins of the stage rule. On `origin/main` it refused `DEVOPS_CLI_ROADMAP_STATE_USER='sweep'` on `prepare` and `publish` (2 entries). With this change it refused 0 entries. With the value `router`, or with the name on `agent`, it refused 1 entry.

## Existing Tool Considered
- A standard CEL runner (the policy header names this use) or the Kyverno CLI (`kyverno apply` with ValidatingAdmissionPolicy support) can apply the policy to the Jobs of the templates. Neither is in the devtools image, and the repository has no CEL library since #9139 removed `cel-expr-python`. #8041 deleted the gate check `tests/gate/k8s_checks/job_admission_policy.py`, which did this, as a test of manifest values. So this change adds no check. #9493 adds the check: a server-side dry run of the template Jobs after the sync, or a validator in the devtools image.
- The change deletes no internal code.
