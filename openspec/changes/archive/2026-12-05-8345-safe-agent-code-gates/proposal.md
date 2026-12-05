# Proposal: #8345

## Why
The owner decision of 2026-12-03 states that an agent performs every project step that a CLI command covers. Two code gates still block agent work: G1 prevents an agent from claiming an item held by `owner/service`, and G2 blocks `devops gh issue close --reason duplicate --duplicate-of`. Gate G3 (`devops gh api` protected routes for rulesets, repository variables, and webhooks) remains active until #8227 and #7497 deliver the IaC paths. Gate G6 (provider spend limit raises) stays with a person until the reconcile reads provider limits and #3066 adds budgets.

## What Changes
- **Part A (G1)**: Allow `devops roadmap claim <n> --as agent` to take an `owner/service` item when the item has no open pull request, no branch naming the issue, and no passed `publish` Job record. Update `claim_held`, `HELP.roadmap.claim`, and the claims table in `docs/ROADMAP_WORKFLOW.md`.
- **Part B (G2)**: Declare `--duplicate-of` and add `duplicate` to `IssueCloseReason` in `devops gh issue close` and `PASSTHROUGH_REGISTRY`. Enforce agent limits: distinct issue in the same repository (open or closed as `completed`), no open pull request or open child on the closed issue, a closing comment naming the duplicate target, max 20 closes per run, and never during the flagging intake run. Update `intake_possible_duplicate_reason`, `HELP.gh`, `docs/commands/gh.md`, `SECURITY.md`, and `docs/MCP_TOOLS.md`.
- **Part C (G3)**: Post the G3 table row and two acceptance lines on #8227 and #7497.
- **Part D & ADR 0052**: Add `docs/adr/0052-an-agent-takes-work-from-the-service-and-closes-a-duplicate.md` citing ADR 0038 without superseding it, recording G1–G6 verdicts and the G6 revisit condition.

## Capabilities
- `roadmap-item-claim`: Permit agent claims on free `owner/service` items while stopping on active Service branches, open pull requests, or passed `publish` jobs.
- `gh-issues-close`: Permit `--reason duplicate --duplicate-of <m>` with `--confirm` and safety limits while keeping unknown reasons and `--comment-file` refused.

## Impact
- CLI users and agents gain bounded G1 and G2 automation; MCP exposes `duplicate_of` and `confirm` on `gh_issue_close` within `PASSTHROUGH_REGISTRY` bounds.
- `tests/invariants/test_adr_records.py` and `tests/roadmap/test_roadmap_adr.py` verify ADR 0052 and token headroom.

## Feasibility
Verified against `claim.py`, `passthrough.py`, `commands/gh.py`, `github/issues.py`, `gh issue close --help`, and `docs/adr/README.md`.

## Existing Tool Considered
GitHub CLI `gh issue close --reason duplicate --duplicate-of`, the existing `devops roadmap claim` store writer, `devops tf converge`, and the `devops gh api` route guard cover all mechanisms. No new dependency is needed.
