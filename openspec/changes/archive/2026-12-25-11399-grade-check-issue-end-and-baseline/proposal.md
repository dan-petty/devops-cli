# Proposal: #11399 and #11401

## Why

`devops roadmap step grade-check` runs every 6 hours in mode `plan`. Two groups of defects stop the mode `on`.

**The issue of a workflow has no end (#11399).** A grade-100 issue closes only when `stable_100_days` is 7 or more, and the command never sets this parameter. After an agent does the measure check and closes the issue, the next run files it again, because the step reads open issues only. An open issue whose held grade becomes `too few` stays open, because no close rule reads that grade.

**The efficiency signal does not work (#11401).** The WorkflowTemplate gives the step no Prometheus address, so a run reads no baseline and says nothing about it. The rule behind the signal compares two different measures while the baseline is not ready: the 7-day mean for each success with the 28-day median. A few large attempts raise the mean far above the median with no rise of the usage.

## What Changes

- A closed grade-100 issue stops a new one until the workflow leaves grade `100`.
- An open grade issue closes with one comment when its held grade becomes `too few`.
- The parameter `stable_100_days` and its close rule go away.
- WorkflowTemplate `grade-check` sets `DEVOPS_CLI_PROMETHEUS_URL`.
- In cold start, the efficiency signal compares the recorded 7-day median with the recorded 28-day median. `devops roadmap eval grades` uses the same rule. The mean stays a number of the report and of the issue body.
- A run that reads no baseline logs one line that names the cause. The JSON line of each run gives the number of workflows with a baseline.

The change fits one pull request. The address must not go live before the rule is correct, so one pull request holds both.

## Capabilities

### Modified Capabilities

- `roadmap-grade-check`: the end of each grade issue, and the visible baseline read.
- `roadmap-job-grades`: the cold-start rule of the efficiency signal.

## Impact

- Source: `src/devops_cli/roadmap/steps/grade_check.py`, `src/devops_cli/roadmap/job_grade_report.py`.
- Manifest: `k8s/devops/workflowtemplate-grade-check.yaml`. The network policies already admit the pod to Prometheus.
- Documents: `docs/roadmap/job-success.md`, `docs/CLUSTER.md`.
- The mode of the step stays `plan`. #8866 sets it to `on`.

## Feasibility

**Premise verdict:** holds, read on 2026-12-25 from the cluster with version 0.424.8.

- The 22 runs of 9 days wrote 198 JSON lines, and each holds `"signals":[]`. The 22 runs plan the same grade-100 create for dan-petty/devops-cli, and the 22 runs plan it for dan-petty/homelab.
- The live WorkflowTemplate `grade-check` has no `DEVOPS_CLI_PROMETHEUS_URL`. NetworkPolicy `grade-check-loki-egress` and the ingress policy of namespace `monitoring` admit its pods on TCP 9090.
- Prometheus holds recorded series for each of the 9 repositories, and no baseline is ready for dan-petty/devops-cli and dan-petty/homelab.
- With the live lines of `refine` in dan-petty/devops-cli, the mean is 9.25 times the 28-day median, and the 7-day median is 1.09 times the 28-day median.

## Existing Tool Considered

The Prometheus recording rules of #5174 compute the medians, and the issue search that the step sends returns closed issues with their close time. The change adds no dependency. Internal code deleted: the `stable_100_days` rule, the second copy of the baseline medians in `WorkflowGradeHistory`, and the mean input of `efficiency_exceeded`.
