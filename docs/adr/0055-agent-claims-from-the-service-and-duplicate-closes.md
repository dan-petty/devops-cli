---
status: accepted
date: 2026-12-05
decision-makers: [owner]
issue: 8345
body-hash: 1afec604e3514c8ce978396da81214a3dfbd782c9c18142be929a0bcfab7e31b
---

# Agent claims from the Service and duplicate closes

## Context and Problem Statement

The owner decision of 2026-12-03 sets agents to perform every project step a CLI command covers, while [SECURITY.md](../../SECURITY.md#agent-steps) lists claims and duplicate closes as agent work. Six code gates on `main` blocked agent calls, requiring explicit verdicts, safe operating limits, and second-agent reviews without superseding [ADR 0038](0038-owner-decisions-on-what-agents-may-do.md).

## Decision Drivers

- Keep one command seam, explicit limits, and a second-agent review comment on every opened gate.
- Protect live cluster workloads, repository security boundaries, and money-bearing provider accounts.
- Preserve existing [ADR 0038](0038-owner-decisions-on-what-agents-may-do.md) citations until the owner-decisions follow-up moves them to [SECURITY.md](../../SECURITY.md).

## Considered Options

- **G1 (`roadmap/claim.py` `owner/service` -> `owner/agent`)**: open with Service-work guard; rejected keeping person-only block since `prepare`/`publish` stop on `owner/agent` (#3702).
- **G2 (`gh issue close --reason duplicate --duplicate-of`)**: open with target, open-work, comment, intake-run, and 20-close limits; rejected `not planned` (loses GitHub duplicate link).
- **G3 (`gh api` protected routes: rulesets, variables, webhooks)**: stays closed on the direct API route; open paths land via IaC as code (#8227, #7497).
- **G4 (`tf/infra` `agent_access` ceiling)**: stays closed; only the owner edits `config.yaml`.
- **G5 (`infra node drain --force`)**: stays closed; forced drains delete unowned pods and need person approval.
- **G6 (provider `spend_limit` raise)**: stays closed with a person for now; rejected an agent standing-cap raise until billing reconcile and budgets ship (#8342, #3066).

## Decision Outcome

- **G1 (Gap, opened):** `devops roadmap claim <n> --as agent --confirm` claims an `owner/service` item when it has no open pull request, no branch matching `<n>`, and no passed `publish` Job record (`implement.published_sha` or `implement.result=drafted`), capped at 20 per run, with a second-agent comment confirming nothing was pushed.
- **G2 (Gap, opened):** `devops gh issue close <n> --reason duplicate --duplicate-of <m> --confirm` closes a duplicate when `m` is another open or completed-closed issue of the same repository, `n` has no open pull request or open child, a comment names `#<m>`, the run is not the flagging intake run (#2223), and the run has fewer than 20 duplicate closes. A second agent reviews both issues and reopens if wrong.
- **G3 (Stays):** Protected `devops gh api` routes stay blocked; #8227 widens `devops tf converge` for rulesets and #7497 moves webhooks and repository Actions variables into `tf/modules/github-repository`.
- **G4 & G5 (Stays):** `agent_access` ceilings and `infra node drain --force` remain person-only.
- **G6 (Stays, revisit defined):** Provider spend-limit raises stay with a person because they move money and require a provider login. **Revisit condition:** revisit an agent standing-cap option after OpenRouter billing reconcile (#8342) passes 7 days in a row and #3066 closes with per-item and daily budgets.

### Consequences

- Good, because agents finish claims and duplicate cleanup through bounded CLI commands instead of halting on stale gates.
- Good, because G3, G4, G5, and G6 keep defense-in-depth over repository controls, cluster pods, and billing limits.
- Bad, because G1 and G2 add pre-flight checks before mutating GitHub state.

### Confirmation

`tests/roadmap/test_roadmap_claim.py`, `tests/commands/test_gh_issues_close.py`, `tests/core/test_passthrough.py`, and `tests/invariants/test_adr_records.py` verify the gate behavior, run limits, and record rules.

## More Information

- [ADR 0038](0038-owner-decisions-on-what-agents-may-do.md)
- [SECURITY.md](../../SECURITY.md#agent-steps)
- [ROADMAP_WORKFLOW.md](../ROADMAP_WORKFLOW.md)
- Issues #8345, #8342, #8227, #7497, and #3066

## Status History
