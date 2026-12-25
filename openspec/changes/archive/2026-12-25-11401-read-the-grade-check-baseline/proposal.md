# Proposal: #11401

## Why

The efficiency signal of `devops roadmap step grade-check` does not work in the cluster (#11401). The WorkflowTemplate gives the step no Prometheus address, so a run reads no baseline and says nothing about it. The rule behind the signal compares two different measures while the baseline is not ready: the 7-day mean for each success with the 28-day median. A few large attempts raise the mean far above the median with no rise of the usage.

## What Changes

- WorkflowTemplate `grade-check` sets `DEVOPS_CLI_PROMETHEUS_URL`.
- In cold start, the efficiency signal compares the recorded 7-day median with the recorded 28-day median. `devops roadmap eval grades` uses the same rule. The mean stays a number of the report and of the issue body.
- A run that reads no baseline logs one line that names the cause. The JSON line of each run gives the number of workflows with a baseline.

The change fits one pull request, together with #11399 in the same step. The address must not go live before the rule is correct.

## Capabilities

### Modified Capabilities

- `roadmap-grade-check`: the visible baseline read.
- `roadmap-job-grades`: the cold-start rule of the efficiency signal.

## Impact

- Source: `src/devops_cli/roadmap/steps/grade_check.py`, `src/devops_cli/roadmap/job_grade_report.py`.
- Manifest: `k8s/devops/workflowtemplate-grade-check.yaml`. The network policies already admit the pod to Prometheus.
- Documents: `docs/roadmap/job-success.md`, `docs/CLUSTER.md`.

## Feasibility

**Premise verdict:** holds, read on 2026-12-25 from the cluster with version 0.424.8.

- The 22 runs of 9 days wrote 198 JSON lines, and each holds `"signals":[]`.
- The live WorkflowTemplate `grade-check` has no `DEVOPS_CLI_PROMETHEUS_URL`. NetworkPolicy `grade-check-loki-egress` and the ingress policy of namespace `monitoring` admit its pods on TCP 9090.
- Prometheus holds recorded series for each of the 9 repositories, and no baseline is ready for dan-petty/devops-cli and dan-petty/homelab.
- With the live lines of `refine` in dan-petty/devops-cli, the mean is 9.25 times the 28-day median, and the 7-day median is 1.09 times the 28-day median.

## Existing Tool Considered

The Prometheus recording rules of #5174 compute the medians. The change adds no dependency. Internal code deleted: the second copy of the baseline medians in `WorkflowGradeHistory`, and the mean input of `efficiency_exceeded`.
