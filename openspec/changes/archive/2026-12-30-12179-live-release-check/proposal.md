# Proposal: #12179

## Why
A release image is built once, smoke-tested, scanned and signed before it gets a tag, and Argo CD deploys it from git. After that, nothing says whether the release works (#12179). A pod can be healthy while its jobs fail, as in #9468. REL-10 of `docs/guidelines/production-readiness.md` asks for a check after the rollout, and today that check is a list of commands that a person runs.

## What Changes
- The step `devops roadmap step release-check` finds the release that went live 30 minutes ago, and reads its logs from Loki and its metrics from Prometheus.
- CronJob `roadmap-release-check` runs the step two times each hour, with an egress policy for Loki and Prometheus.
- In mode `on`, a release that passes gets one line in its GitHub release, and a release that does not gets one issue in `roadmap.incident.issue_repo`.
- The settings `roadmap.release_check.mode` (default `plan`) and `roadmap.release_check.max_error_lines` (no default).

## Capabilities
- `roadmap-release-check` (new)

## Impact
The step adds one module of queries, one step and one command. Mode `plan` writes nothing to GitHub. The ingress policies of namespaces `logging` and `monitoring` in dan-petty/homelab must admit the pods first, or each run fails its reads. The change fits one pull request.

## Feasibility
- **The time and the commit of a deploy.** `gh api "repos/dan-petty/devops-cli/deployments?environment=devops&per_page=30"` gave one deployment for each deployed release on 2026-12-30, and the commit of the newest one is the commit of tag `v0.454.0`. The endpoint needs no token permission for a public repository ([List deployments](https://docs.github.com/en/rest/deployments/deployments#list-deployments)).
- **The window.** The last 30 deployments have gaps of more than 75 minutes. The alert `RoadmapSweepStalled` says that the first sweep after a deployment can need 25 minutes. So 30 minutes hold one sweep and end before the next deploy.
- **The version in the metrics.** `src/devops_cli/telemetry/tracer.py` sets the resource attribute `service.version`, which the OTLP receiver of Prometheus writes as the label `service_version` of `target_info`.
- **The write.** `src/devops_cli/roadmap/release_review.py` already adds a marked line to the body of a published release. Contents write is in `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS`.
- **Not proved here.** No query ran on the live cluster. Mode `plan` shows the answer of each query before mode `on` writes.

## Existing Tool Considered
- **An Argo CD PostSync hook** is the usual place of a smoke test. A hook that waits 30 minutes keeps the sync open, and the next release waits behind it. ADR 0068 gives a second reason: the app `devops` was Degraded in 28% of 14 days, so the hook would start late or not at all.
- **Argo Rollouts analysis** compares two versions that share the traffic. Most of the work here runs in jobs, and the cluster does not run Argo Rollouts.
- **`devops roadmap eval grades --since-version`** compares the job success of two versions. It needs 20 attempts on each side, so it answers too late.
