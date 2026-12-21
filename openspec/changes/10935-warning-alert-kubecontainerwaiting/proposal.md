# Proposal

## Why

Warning alert `KubeContainerWaiting` fired on 2026-12-21 for pod `review-1991-dc244eceed04d8327bc6cffe5eb061194fa5995e-mqn7k` in namespace `devops`: container `publish` stayed in `PodInitializing` for longer than 1 hour (#10935). The review Job sets `activeDeadlineSeconds` to `REVIEW_JOB_DEADLINE_SECONDS`, which is 3600 seconds at this commit, equal to the 1-hour window of the alert. The Job controller can therefore keep the review pod alive with a waiting container for the whole alert window, and the alert fires.

Cause: the review Job deadline is 3600 seconds, equal to the 3600-second `KubeContainerWaiting` window, so a review Job whose pod waits in `PodInitializing` can stay alive for the full alert window; the change lowers the deadline to 3300 seconds so the Job controller ends the Job 5 minutes before the alert fires.

## What Changes

- Lower `REVIEW_JOB_DEADLINE_SECONDS` in `src/devops_cli/roadmap/review_row.py` from 3600 to 3300 seconds, and update its comment to say that the deadline stays below the 3600-second `KubeContainerWaiting` window.
- Keep `ttlSecondsAfterFinished: 86400` of CronJob `devops-cli-runner`. `build_job` copies it to each review Job, so Kubernetes deletes the Job and its pod after it ends. No manifest changes.
- Add tests in `tests/roadmap/test_roadmap_review_row.py` that build the review Job with `review_unit` and `runner_job`, and assert that `spec.activeDeadlineSeconds` is `REVIEW_JOB_DEADLINE_SECONDS` in the range above 0 and at most 3300, and that `spec.ttlSecondsAfterFinished` is 86400.
- Add requirements to capability `roadmap-pr-review` for the review Job deadline and its completion TTL. The deadline changes the Job that the Service creates in the cluster, so the change carries a spec delta.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-pr-review`: add one requirement for the review Job deadline below the `KubeContainerWaiting` window and one requirement for the review Job completion TTL.

## Impact

- Source: `src/devops_cli/roadmap/review_row.py`.
- Tests: `tests/roadmap/test_roadmap_review_row.py`.
- Specs: `openspec/specs/roadmap-pr-review/spec.md` after archive.
- No change to `k8s/devops/cronjob-runner.yaml`, `k8s/devops/monitoring/`, `k8s/devops/roadmap-service/admissionpolicy.yaml`, settings, dependencies or egress. The alert rule is in `dan-petty/homelab` and does not change.

## Feasibility

**Premise verdict:** holds

- The alert is for a review pod that waits past the alert window. The issue body records the firing alert `KubeContainerWaiting` for a `review-1991-*` pod in namespace `devops`, and Alertmanager reported the alert as firing when this run started. The issue is open in the read-only snapshot, and no merged change names the alert.
- `REVIEW_JOB_DEADLINE_SECONDS` is 3600 at `src/devops_cli/roadmap/review_row.py:32`, and `review_unit` passes it as `deadline` at `src/devops_cli/roadmap/review_row.py:111`. `build_job` replaces `spec.activeDeadlineSeconds` with `deadline` at `src/devops_cli/k8s/cluster_job.py:906-907`.
- A probe with `uv run python` builds the review Job with `review_unit` and `runner_job` from `k8s/devops/cronjob-runner.yaml` and prints `const 3600`, `activeDeadlineSeconds 3600`, `ttlSecondsAfterFinished 86400`, `template_ttl 86400` and `template_deadline 7200`. The Job deadline equals the 3600-second alert window, and the Job keeps the template TTL.
- CronJob `devops-cli-runner` sets `ttlSecondsAfterFinished: 86400` at `k8s/devops/cronjob-runner.yaml:36`. `build_job` copies `spec.jobTemplate.spec` at `src/devops_cli/k8s/cluster_job.py:865` and replaces only `activeDeadlineSeconds` at `:906-907`, so the review Job keeps the positive TTL.
- The admission policy requires `activeDeadlineSeconds` above 0 and at most 14400 for a runner Job at `k8s/devops/roadmap-service/admissionpolicy.yaml:567-572`, so 3300 seconds is admitted.
- The SLO query `k8s/devops/monitoring/slos/runner-jobs-duration.yaml:37-39` counts a completed runner Job with a duration of 3600 seconds or more as an error, so 3300 seconds also stays below the SLO error threshold.
- Not confirmed in this plan: a live cluster read of the review Job and its pods was not run, because this checkout has no cluster credential. The post-release agent check in the tasks confirms the pod state and the absence of an alert series.
- One pull request; no dependency.

## Existing Tool Considered

The alternatives check of 2026-12-21 in the issue body gives the verdict `none` and names no tool. The cluster already runs kube-state-metrics, Prometheus and Alertmanager to produce this alert, and no open tool lowers the review Job deadline. The change adds no tool and changes one constant and its tests. Written cost: about 10 lines of code and tests, about 1,500 tokens to write, 800 tokens to keep, and about 1 hour of elapsed time. Internal code deleted: none.
