# Design

## Context

See `proposal.md` - Why. `review_unit` builds the `RunnerUnit` of a due review with `deadline=REVIEW_JOB_DEADLINE_SECONDS` (`src/devops_cli/roadmap/review_row.py:94-115`), and the constant is 3600 at `src/devops_cli/roadmap/review_row.py:32`. `runner_job` passes the unit to `build_job` (`src/devops_cli/roadmap/job_launcher.py:126-129`). `build_job` deep-copies `spec.jobTemplate.spec` of CronJob `devops-cli-runner` (`src/devops_cli/k8s/cluster_job.py:865`) and replaces `spec.activeDeadlineSeconds` with `deadline` (`:906-907`). It keeps `ttlSecondsAfterFinished: 86400` from `k8s/devops/cronjob-runner.yaml:36`.

The admission policy admits a runner Job only with `activeDeadlineSeconds` above 0 and at most 14400 (`k8s/devops/roadmap-service/admissionpolicy.yaml:567-572`). The SLO `runner-jobs-duration` counts a completed runner Job with a duration of 3600 seconds or more as an error (`k8s/devops/monitoring/slos/runner-jobs-duration.yaml:37-39`). The alert `KubeContainerWaiting` is in `dan-petty/homelab` and fires for a container that waits longer than 1 hour; Alertmanager reported it firing when this run started.

## Goals / Non-Goals

**Goals:**

- Lower the review Job `activeDeadlineSeconds` to 3300 seconds, below the 3600-second `KubeContainerWaiting` window and the 3600-second SLO threshold.
- Keep the positive `ttlSecondsAfterFinished` of CronJob `devops-cli-runner` on the review Job.
- Guard both values with tests in `tests/roadmap/test_roadmap_review_row.py`.

**Non-Goals:**

- Change the `KubeContainerWaiting` alert rule or its window in `dan-petty/homelab`.
- Change `activeDeadlineSeconds: 7200` of CronJob `devops-cli-runner` or the deadline of another runner Job row.
- Change the admission policy, the SLO, the runner template or the review Job size.
- Add a setting for the review Job deadline.

## Decisions

### D1: Set `REVIEW_JOB_DEADLINE_SECONDS` to 3300

The value 3300 seconds gives a 5-minute margin below the 3600-second alert window, so the Job controller ends a review Job before the pod can wait past 1 hour. It stays above 0 and below the 14400-second cap of `k8s/devops/roadmap-service/admissionpolicy.yaml:567-572`, and below the 3600-second SLO error threshold of `k8s/devops/monitoring/slos/runner-jobs-duration.yaml:37-39`. The constant remains a module-level `Final[int]`, so no setting, migration or manifest changes.

### D2: Keep the completion TTL in the CronJob template

`build_job` copies `ttlSecondsAfterFinished` from `spec.jobTemplate.spec` at `src/devops_cli/k8s/cluster_job.py:865` and does not replace it, and the template sets 86400 at `k8s/devops/cronjob-runner.yaml:36`. The change adds a test with a template that sets 86400 and a validator command on the rendered manifest, and sets no TTL in `review_unit`. The CronJob template remains the one owner of the TTL value.

### D3: Add two requirements to `roadmap-pr-review`

`roadmap-pr-review` already owns the review Job requirements: args, name, clone and credential isolation (`openspec/specs/roadmap-pr-review/spec.md:208-242`). The deadline and TTL are review Job behavior, so the delta adds two requirements there and modifies no existing requirement. No active change modifies `roadmap-pr-review`.

## Rejected alternatives

- **Change the `KubeContainerWaiting` alert to ignore `PodInitializing`.** The alert rule is in `dan-petty/homelab`, not in this repository: `git grep -n KubeContainerWaiting` in this checkout returns no match. The change would also hide a stuck init container instead of bounding the Job that owns it.
- **Keep the 3600-second deadline.** The probe on the base prints `activeDeadlineSeconds 3600`, equal to the 3600-second alert window, so a review pod can still wait past 1 hour while the Job ends. The SLO query also counts a completed Job of 3600 seconds or more as an error (`k8s/devops/monitoring/slos/runner-jobs-duration.yaml:37-39`).
- **Lower `activeDeadlineSeconds` of CronJob `devops-cli-runner` from 7200.** The template value at `k8s/devops/cronjob-runner.yaml:37` applies to every runner Job row, and `build_job` replaces it with the deadline of each unit at `src/devops_cli/k8s/cluster_job.py:906-907`. A template change would shorten the implement, stage and other rows that need their own deadlines.
- **Set `ttlSecondsAfterFinished` in `review_unit` or `build_job`.** The CronJob template already sets 86400 at `k8s/devops/cronjob-runner.yaml:36`, and `build_job` copies the template spec at `src/devops_cli/k8s/cluster_job.py:865`. A second assignment would duplicate the template value and let the two values diverge.

## Risks / Trade-offs

- A review that needs more than 55 minutes now ends with `DeadlineExceeded` before the alert window. This is the intended bound; the review Job has a 512Mi memory row and its phase work is bounded by the same deadline.
- The alert rule is outside this repository, so the offline checks cannot evaluate its PromQL. The post-release agent check in the tasks confirms the pod state and the absence of an alert series for a review pod.
- The live cluster was not read in this plan. The constant, template fields and policy bounds were confirmed from source and a local probe.
