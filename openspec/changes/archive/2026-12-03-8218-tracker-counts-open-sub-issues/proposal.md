# Proposal

## Why

Issue #8218: `Item.is_tracker` is true when `sub_issues` is above zero, and `sub_issues` is the `total` of `sub_issues_summary` of GitHub. That total counts closed sub-issues. A parent whose sub-issues are all closed stays a tracker for ever, so the stage and refine jobs leave it out. Item #6084 (a P1 security bug) has one sub-issue, #6573, and #6573 is closed. Each stage round logs `stage left out: ... item=#6084 reason=tracker`, and the work of #6084 stays undone. Rule 2 of `AGENTS.md` says that a tracker is worked through its open sub-issues. A parent with no open sub-issue has nothing left to deliver it, so it is a leaf item.

## What Changes

- `IssueRecord` and `Item` get the field `sub_issues_completed`, the `completed` count of `sub_issues_summary`. GitHub gives it in the same listing, so there is no new request.
- `Item.is_tracker` is true when the open count (`sub_issues` minus `sub_issues_completed`) is above zero, or when the item holds the label `type/epic`.
- `sub_issues` stays the total. Intake and the listing snapshot read the total and keep it.
- The change alters the behavior of the stage and refine jobs, so it carries a spec delta for each job.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/selection`: the tracker test counts open sub-issues.
- `roadmap-refine/selection`: the tracker test counts open sub-issues.

## Impact

- `src/devops_cli/roadmap/stores/store.py` and `src/devops_cli/roadmap/stores/github_store.py`.
- The stage, refine, inbox, phase, resolve, return and explain readers of `Item.is_tracker` take the new meaning with no edit: each of them asks whether sub-issues still deliver the item.
- `IssueRecord.model_json_schema()` changes, so `LISTING_SCHEMA_KEY` changes. A stored listing snapshot of the old schema is then read in full once. No migration code is needed.
- The change fits one pull request.

## Feasibility

Confirmed on `origin/main` (v0.273.x): `github_store.py` line 238 reads `sub_issues_summary.total`, and `store.py` line 669 tests `self.sub_issues > 0`. The issue gives the API answer for #6084: `{"completed":1,"percent_completed":100,"total":1}`. `git grep` lists each reader of `is_tracker` and of `sub_issues`: `dependencies`, `explain`, `inbox`, `phase`, `refine`, `resolve`, `return_item` and `stage` use `is_tracker` as "sub-issues still deliver this item", which is the open count. `intake.py` (the candidate shortlist and the join of a new item) and `listing_snapshot.merged` use the total as "has a child" and move it by one when a child joins or leaves. They keep the total.

## Existing Tool Considered

The REST field `sub_issues_summary` of GitHub already gives `completed`. The change adds one field that reads it. It builds no counter and makes no request. It deletes no internal code. Cost to build a separate count with a request per item: more tokens and a rate-limit cost on each listing, so it is rejected.
