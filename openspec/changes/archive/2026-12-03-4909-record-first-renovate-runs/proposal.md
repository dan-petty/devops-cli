# Proposal: #4909

## Why

The Renovate section of `docs/CLUSTER.md` gave no measured record of the self-hosted Renovate runs. #6684 moved the workload to dan-petty/homelab#95, so the earlier design that measured the old deployment cannot be built. The first full week of the CronJob has ended (2026-11-23 to 2026-11-29), so the push count of #6129 now exists. The acceptance of #4909 and #6129 held the cap "40 or fewer" Renovate pushes in the first full week, and the measure shows 100 pull requests and 115 pushes in that week. An agent wrote that cap, so an agent reviews the options and rewrites it.

## What Changes

- The Renovate section of `docs/CLUSTER.md` records the run time of each repository, the request counts that dan-petty/homelab#366 measured, the eight volumes with the read-only root, the warning of the run, the Dependency Dashboard, the security pull request, and the count of pull requests and pushes of the first full week with the commands that repeat the counts.
- The cap of 40 becomes 150 pushes in a full week. The options review is in the comment of #6129 and the issue texts of #4909 and #6129 carry the new acceptance.
- The record states that `prHourlyLimit` 2 did not throttle the burst of 2026-11-23: 11 pull requests opened in 3 minutes. The cause is not known.
- This pull request delivers #4909. It records the first full week for #6129, which names the same section. The two items edit one document, so one pull request holds both. `devops pr check-readiness` allows one closing keyword, so #6129 is named with `Refs`.

## Capabilities

None. The change adds documentation only, so `skip_specs` is true.

## Impact

`docs/CLUSTER.md` only. No code, no manifest and no setting changes.

## Feasibility

- CronJob `renovate` in namespace `devops` exists (schedule `17 */2 * * *`, created 2026-11-16 19:20 UTC, label `helm.sh/chart: renovate-47.11.0`). Its Jobs of 2026-12-03 are `Complete` in 8 min 24 s and 8 min 50 s. The pod template has eight volumes and four containers with `readOnlyRootFilesystem: true` (`kubectl get cronjob renovate -o json`).
- The run log of `renovate-29938697` has `Repository finished` lines with `durationMs` for 10 repositories, one `level` 40 line (`artifactErrors`, a Copier merge conflict in `openspec/config.yaml`), and no 403 or 429 line and no HTTP statistics.
- dan-petty/homelab#366 closed on 2026-12-03 with the request counts of a cold and a warm Job: 1709 and 495.
- The search `uv run devops gh api 'search/issues?q=repo:dan-petty/devops-cli+is:pr+author:app/dan-petty-renovate+created:2026-11-23..2026-11-29' --jq '.total_count'` prints 100. The workflow runs of actor `dan-petty-renovate[bot]` created in the same week hold 115 distinct head commits of `pull_request` runs.

## Existing Tool Considered

`kubectl`, the Renovate run log and the GitHub search API through `devops gh api` cover the read. Renovate has no counter of weekly pushes, and the change builds no code.
