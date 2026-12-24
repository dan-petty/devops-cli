# Proposal: #11336

## Why
Three rows of the exception table in `SECURITY.md` were past their review date (2026-11-19, 2026-12-18 and 2026-12-20). The section Review date says that an agent checks the evidence again, and that the owner renews the row to a named date or removes the exception. The owner extended the three exceptions on 2026-12-24.

## What Changes
The three rows get the approval date 2026-12-24, the review date 2027-01-31 and the result of the new check. The row of the agent egress names #11328 as its tracking issue. No control, no scope and no code changes, so the change has no spec delta.

## Capabilities
None. Each control works as before.

## Impact
The table states the exceptions that are in force and the date of their next review. The change fits one pull request.

## Feasibility
Checked on 2026-12-24:

- **OS packages:** the Trivy scan of the devtools image detects `debian forky/sid` and reports 0 findings in OS packages (job "Build, test and scan (linux/amd64)" of run 51586589919 of dan-petty/devtools). So the scan still does not cover them.
- **CRITICAL gate:** the same scan reports 316 HIGH or CRITICAL findings that have a fix, all in Go binaries. The open code scanning alerts show that 2 of them are CRITICAL.
- **Agent egress:** the live NetworkPolicy `devops-default-perimeter-egress` admits TCP 443 to each public address and selects the agent pods.

## Existing Tool Considered
None is necessary, because the change edits three table rows. `tests/invariants/test_agents_md.py` checks the form of the table.
