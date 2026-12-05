# Proposal: #8320

## Why
`check_stale_issue_cues` currently treats every added folder under `openspec/changes/`—including active plan or part-delivery folders (`openspec/changes/<n>-<slug>/`)—as delivery of issue `#<n>`. As a result, a part-delivery or plan branch flags true pending lines (`once #<n>`, `until #<n>`) in living documents and forces authors to delete valid notes.

## What Changes
- Narrow `_delivered_issues` in `src/devops_cli/docs/stale_issue.py` so only added archived change folders (`openspec/changes/archive/<date>-<n>-<slug>/`) mark issue `n` as delivered.
- Update `tests/docs/test_docs_stale_issue.py` and `openspec/specs/docs-reference-checks/spec.md` so an added active change folder gives no stale-issue cue finding, while an added archived folder keeps flagging pending cue lines.

## Capabilities
- `docs-reference-checks`: narrow delivered-issue detection in `check_stale_issue_cues` to archived change folders only.

## Impact
- Prevents false-positive stale-issue doc errors on plan and part-delivery branches.
- Modifies `src/devops_cli/docs/stale_issue.py`, `tests/docs/test_docs_stale_issue.py`, and `openspec/specs/docs-reference-checks/spec.md`.

## Feasibility
Confirmed on `origin/main`: `src/devops_cli/docs/stale_issue.py:55-60` unions `folders_by_issue(listing, _ACTIVE_FOLDER) | folders_by_issue(listing, _ARCHIVED_FOLDER)`, which causes active folders under `openspec/changes/` to match.

## Existing Tool Considered
None found (`devops-roadmap-alternatives: none`). No external tool parses project-specific OpenSpec folder delivery states from git diff paths; narrowing `_delivered_issues` removes `_ACTIVE_FOLDER` from one function at negligible maintenance cost.
