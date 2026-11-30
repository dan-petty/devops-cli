# Proposal: #7906

## Why
#7906: the weekly OpenSSF Scorecard run publishes no result, and it ends green. Run 46367976147 of 2026-11-30 logged HTTP 400 `workflow contains global env vars or defaults`. `scorecard.yml` sets a top-level `env` block, which the publication rules refuse, and `fail_on_publish_error` is false by default. `codeql.yml` does not run: its workflow is `disabled_manually`, and CodeQL default setup scans the repository.

## What Changes
- `scorecard.yml` sets no top-level `env` block. `DO_NOT_TRACK` does not move to the job. A header comment gives the reason.
- The step `Run analysis` sets `fail_on_publish_error: true`.
- `codeql.yml` is deleted. `docs/guidelines/production-readiness.md` and the permissions requirement of `ci-openssf-scorecard` name it no more.

The change fits one pull request.

## Capabilities
- `ci-openssf-scorecard`: one new requirement for the publication. A permissions requirement for three workflows replaces the one for four.

## Impact
- A publication that the API refuses fails the run. The step `Upload to code-scanning` then does not run in that run.
- No check name changes. `Scorecard Analysis` stays. CodeQL default setup makes the CodeQL checks.
- `DO_NOT_TRACK` leaves this one workflow, because the variable costs the publication (SECURITY.md rule 9 keeps a function that the user needs).

## Feasibility
Confirmed on 2026-11-30:
- The log of job 141678006324 shows `fail_on_publish_error: false`, then `http response 400 ... workflow contains global env vars or defaults`.
- `action.yaml` of `ossf/scorecard-action` at `23f22cd` (v2.6.0) has the input `fail_on_publish_error`, default `false`.
- The [workflow restrictions](https://github.com/ossf/scorecard-action#workflow-restrictions) refuse `env` and `defaults` on the workflow and on the scan job.
- Source of the API check, `api/app/server/verify_workflow.go` of `ossf/scorecard-infra`, read for each later rule: the changed workflow has one job with `id-token: write`, no container, no service, three steps from the allowed list, and the label `ubuntu-26.04`. The label matches `^ubuntu-(latest|\d{2}\.\d{2})(-arm)?$` at version 22.04 or later. This is a read of the source. The run after the merge is the live proof.
- The API of this repository gives `disabled_manually` for `CodeQL Advanced`, and default setup `configured` for `actions` and `python`.
- Each of the 30 newest commits of `main` comes from a pull request with a successful `CodeQL` check run of the app `github-advanced-security`. The Scorecard check `SAST` reads these check runs (`checks/raw/sast.go` of `ossf/scorecard` v5.7.0), so its top score does not need the deleted file.

## Existing Tool Considered
`ossf/scorecard-action` publishes the result and has the input that fails a refused publication. CodeQL default setup of GitHub does the analysis. The change builds nothing. It deletes `codeql.yml` and the `env` block.
