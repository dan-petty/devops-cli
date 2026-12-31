# Proposal: #12236

## Why

A Renovate pull request whose checks fail has no owner (#12236). The fix-checks unit takes the pull requests of the Service only, and `docs/SDLC.md` says that nobody pushes to a `renovate/*` branch. From December 16 to 30, 40 Renovate pull requests of 5 repositories had a failed check. 27 of them ended before an issue would help: a new run or a rebase of Renovate passed, or a person pushed a fix. The other 13 were still red 6 hours after they opened, and 5 of those stayed red for more than a day.

The job `renovate-artifacts` was made for one of these cases, a `uv.lock` that `uv` cannot resolve. It reads check runs, and Renovate writes `renovate/artifacts` as a commit status, so it selects no pull request.

## What Changes

- At the end of each round, the row `watch` looks at the Renovate pull requests that it read. One that is older than 6 hours, with a failed check and no check that runs, gets one `fix(deps)` issue.
- The issue names the update, the failed checks and the rule of `docs/SDLC.md`: the fix comes from its own branch with the new version in it, and nobody pushes to the branch of Renovate.
- The issue is a normal candidate. Intake places it, refine and its review judge it, and the implement job delivers it. A person merges.
- The round files at most 1 issue in 24 hours and leaves at most 2 open, for each repository. An update gets one issue. An update that an open issue or pull request names, or that has an owner label, gets none.
- When the Renovate pull request is no longer open and no work on the issue started, the round closes the issue.
- The settings `roadmap.renovate_repair.*` hold the mode (`off`, `plan`, `on`), the hours and the two limits. The cluster runs `on`.
- The command `devops roadmap renovate-artifacts` and its workflow go. The new round reads commit statuses too, so it covers their case.

The change fits one pull request.

## Capabilities

### New Capabilities

- `roadmap-renovate-repair`: which Renovate pull request gets an issue, the limits, and when the issue closes.

### Removed Capabilities

- `roadmap-renovate-artifacts`: the round above covers its case.

## Impact

- Source: `src/devops_cli/roadmap/renovate_repair.py` (new), `watch_row.py`, the settings and the messages. `renovate_artifacts.py`, its command and its tests go.
- `.github/workflows/renovate-artifacts.yml` goes, and `k8s/devops/configmap.yaml` sets the mode.
- GitHub: no new request in a round with nothing due. The GraphQL read of the row gets two more fields, and the issues come from the listing that the row holds.
- The repositories of `service.repos` only. A repository outside that list gets no issue.

## Feasibility

- The count comes from the workflow runs of the 40 pull requests, read on 2026-12-31. With 3 hours the round would file 18 issues, with 6 hours 13 and with 12 hours 8. With 6 hours, no day had more than 3 for all repositories together.
- Commit statuses: `GET /repos/{owner}/{repo}/commits/{sha}/statuses` holds `renovate/artifacts` for #12227, and `GET .../check-runs` does not. The log of the last scheduled run of `renovate-artifacts` ends with `selected=0`.
- The token of the row `watch` has `issues: write` (`ROW_TOKEN_PERMISSIONS`).
- The mode starts at `on`, because the round replaces a live job (ADR 0048), and the 40 pull requests above are its plan run. Of its 13 issues, 2 came less than 15 minutes before the pull request ended, and 11 came 4 hours or more before.
- Not checked: how often the implement job repairs such an update. The first issues show it.

## Existing Tool Considered

Renovate rebases a branch and merges it after its checks. It has no setting that files an issue for a failed check, and its Dependency Dashboard lists each open update with no check state. The change builds about 270 lines on the row that already reads these pull requests, and it deletes 520 lines and one scheduled workflow. Estimated cost: 150,000 tokens to build and 10,000 tokens a month to keep.
