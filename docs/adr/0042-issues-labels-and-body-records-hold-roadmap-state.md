---
status: accepted
date: 2026-11-29
decision-makers: [owner]
issue: 5235
tracker: 5233
supersedes: ["0001", "0016"]
body-hash: 62d2c171660764fb8616199576fb2afc7df9dcf7a7f9649239125e5db650740f
---

# Issues, labels, and body records hold roadmap state

## Context and Problem Statement

Earlier roadmap records conflict with the codebase: labels and milestones hold Item fields rather than private GitHub project boards, milestones are planning buckets rather than releases, no command renders `docs/ROADMAP.md`, and issue-field support for personal accounts stays unverified. Consolidating the live roadmap-state rules from ADR 0001, ADR 0002, ADR 0013, and ADR 0016 into one record keeps every workflow aligned with the code and within the alternatives token cap.

## Decision Drivers

- A GitHub App owned by a personal account cannot read or write user project boards ([ADR 0015](0015-roadmap-jobs-act-as-a-github-app-on-the-personal-account.md)).
- Automation must never revert a field or claim set by a person.
- The active ADR set must stay concise to preserve the alternatives token budget (`#5049`).

## Considered Options

- **GitHub issues, scoped `family/value` labels, planning milestones, and hidden JSON body records**: chosen.
- **Markdown source (`docs/ROADMAP.md`) or YAML/TOML file synced to GitHub**: rejected, because commit-per-change churn and fragile sync break multi-repo work (`#1952`).
- **GitHub project boards via classic token or board mirror**: rejected, because user-owned boards reject personal GitHub Apps and mirrors drift.
- **GitHub issue types and issue fields**: deferred until the issue-field spike (`#6160`) verifies App writes, webhook events, and board views on a user repository.
- **Extra labels for inbox states (`needs-owner`)**: rejected, because `devops roadmap inbox` derives wait and duplicate states from typed job-record causes (`#5482`).

## Decision Outcome

Chosen option: "GitHub issues, scoped `family/value` labels, planning milestones, and hidden JSON body records", because GitHub issues hold the canonical state with zero repository commit churn and full webhook observability (`labeled`, `unlabeled`).

- **Items, Candidates, and closed issues.** Issues with a `priority/*` label are Items (written by intake and the `inherit` step, `#5510`); open issues without one are Candidates. Labels hold `status/*`, `priority/*`, `value/*`, `effort/*`, and single-value `owner/*` claims (`owner/service`, `owner/agent`, `owner/human`). Milestones are planning buckets, not releases. On close, `.github/workflows/clear-status.yml` removes `status/*` and `owner/*`.
- **Hidden job record and single-PATCH writes.** Each issue body ends with `<!-- devops-roadmap-record {...} -->` storing last-written values and step marks. Each field update reads the issue first and sends one `PATCH` replacing the family, writing the full label list, and saving the body record. Because GitHub lacks conditional writes across fields, in-process locks cover single-process lanes while [ADR 0021](0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md) rules 2-4 govern shared cluster/Valkey state across workers.
- **Never-revert rule (restated from ADR 0002).** Before writing a field or claim, read the issue. If the live value differs from both the job's stored value and the target value (or two labels of one family exist), abort without overwriting the person's change.
- **Planner commands stay deleted (restated from ADR 0013).** `devops roadmap reprioritize`, `close`, `render`, and `migrate`, plus `docs/ROADMAP.md` rendering, remain deleted (`#1952`).
- **No inbox-state labels (`#5482`, D4).** Derived inbox classifications stay in code unless a GitHub query filter proves necessary; unused-label cleanup belongs to `#5503`.

### Consequences

- Good, because all actors read one canonical GitHub state via standard REST/webhook events without board token limits.
- Bad, because the full label list in a single `PATCH` still has a narrow race window when two writers update different fields concurrently.

### Confirmation

`tests/roadmap/stores/test_roadmap_store_contract.py`, `tests/invariants/test_adr_records.py`, `tests/invariants/test_adr_superseded_citations.py`, and `tests/roadmap/test_roadmap_adr.py`.

## More Information

- Issues `#5235`, `#5233`, `#5482`, `#5503`, `#5510`, and `#6160` (issue-field spike).
- `docs/ROADMAP_WORKFLOW.md`, [ADR 0015](0015-roadmap-jobs-act-as-a-github-app-on-the-personal-account.md), and [ADR 0021](0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md) rules 2-4.

## Status History

2026-11-29: Supersedes ADR 0001 and ADR 0016 (#5235).

2026-12-04: Fact out of date: the Service, not `clear-status.yml`, removes `status/*` and `owner/*` of a closed issue; ADR 0047 holds the cited ADR 0021 rules (#6802, #5245).
2026-12-05: Priority inheritance (#5510) runs in the Service row `inherit`.
2026-12-16: Fact out of date: the spike checked issue-field support for personal accounts; `docs/ROADMAP_WORKFLOW.md` records the result (#6160).
