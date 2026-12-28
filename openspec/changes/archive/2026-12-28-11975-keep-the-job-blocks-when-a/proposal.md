# Proposal

## Why

A docs-audit or pages-health run that finds a changed set of findings writes the whole body of its open finding issue again (#11975). `reconcile_finding_issues` renders the body from the findings alone (`render_finding_body`, `src/devops_cli/roadmap/finding_issues.py:294`) and sends it through `GitHubClient.update_issue_body` (`finding_issues.py:756`). That call does not go through the roadmap store: it takes no record lock and keeps nothing of the old body. The item then loses its job record, its refine section and its alternatives block. A clean run has a related fault: `_plan_missing_groups` builds the edit from the body of the search hit (`finding_issues.py:530-546`), so text that a job wrote after the search is lost. `grade-check` sends body edits through the same client call (`src/devops_cli/roadmap/steps/grade_check.py:1003`) and has the same fault.

## What Changes

- Add a start and an end marker for the finding text and for the grade-check text in `src/devops_cli/config/constants.py`. `render_finding_body` and `_render_body` wrap their own text, including the hidden finding or grade marker, between those markers.
- Add one shared helper in `src/devops_cli/roadmap/body_hash.py` that replaces only the marked own text of a body and keeps every job block after it. When a body has no marker pair, the helper keeps the text from the first job block, by the rule that `_split_report_and_tail` of `src/devops_cli/github/onboard/service_onboard.py:228` uses.
- In `reconcile_finding_issues`, write each planned edit through `RoadmapStore.write_issue_body` with a body read from the store, not through `GitHubClient.update_issue_body`:
  - A changed finding replaces only the marked finding text in the current body and keeps the refine section, the alternatives block and the record block.
  - A clean run rewrites only the miss count of the hidden finding marker in the current body and keeps text that a job wrote after the search.
- In `run_grade_check` and `_apply_grade_actions`, write each planned edit through `RoadmapStore.write_issue_body` with a body read from the store and the marked grade-check text replaced. The record block, refine section and alternatives block stay.
- Keep the `infra drift` and `infra-apply` writers as they are. Only the finding-issue and grade-check writers are in the scope of #11975.
- Add helper tests in `tests/roadmap/test_roadmap_body_hash.py`, and update the finding-issue and grade-check tests for the store write with tests for a preserved record and job blocks, marker placement, and a clean run with a stale search hit.
- No command, option, setting, manifest or dependency changes. The change carries spec deltas because the text and the record of an edited finding or grade-check issue are observable in the issue body.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-finding-issues`: a finding edit keeps the record and job blocks, wraps the finding text between markers, a clean run keeps text written after the search, and the writer uses the roadmap store.
- `roadmap-grade-check`: a grade-check edit keeps the record and job blocks, wraps the grade-check text between markers, and the writer uses the roadmap store.

## Impact

- Changed source: `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/body_hash.py`, `src/devops_cli/roadmap/finding_issues.py`, `src/devops_cli/roadmap/steps/grade_check.py`.
- Changed tests: `tests/roadmap/test_roadmap_body_hash.py`, `tests/roadmap/test_finding_issues.py`, `tests/roadmap/steps/test_roadmap_step_grade_check.py`.
- Unchanged: `src/devops_cli/infra/drift.py`, `src/devops_cli/roadmap/steps/infra_apply.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/stores/github_store.py`.
- No new dependency, setting, manifest or network egress. Each edited issue gets one read of its body from the store before the write.

## Feasibility

Confirmed on release 0.450.5 at commit `c0a9f2e63`. `render_finding_body` builds a body from `group` and `active_findings` only (`src/devops_cli/roadmap/finding_issues.py:294-318`), and `_plan_present_groups` puts that body in `PlannedBodyEdit` (`finding_issues.py:466-490`). `reconcile_finding_issues` sends it with `gh_client.update_issue_body(repo, edit.number, edit.body)` (`finding_issues.py:756`). `_plan_missing_groups` rewrites the misses of `hit.body` (`finding_issues.py:530-546`), which is the body of the search hit and not the current issue. The grade-check writer builds a whole body in `_render_body` (`src/devops_cli/roadmap/steps/grade_check.py:388-461`) and sends it with `gh_client.update_issue_body` in `_apply_grade_actions` (`grade_check.py:1003`). The existing tests `uv run pytest -n 4 tests/roadmap/test_finding_issues.py` (16 passed) and `tests/roadmap/steps/test_roadmap_step_grade_check.py` (63 passed) pass on this base.

The replacement API exists. `RoadmapStore.write_issue_body` keeps the record block (`src/devops_cli/roadmap/stores/store.py:1853-1855`), and `GitHubRoadmapStore.write_issue_body` takes `_record_write_lock` before the read and the write (`src/devops_cli/roadmap/stores/github_store.py:1782-1788`). The store contract test `test_a_body_write_keeps_the_job_record` proves that a body write puts the issue's record block back (`tests/roadmap/stores/test_roadmap_store_contract.py:634-646`). `_sync_onboarding_issue` already writes a marker-bounded report through this method and keeps the text after its end marker (`src/devops_cli/github/onboard/service_onboard.py:303-332`). `block_marker_spans`, `job_block_bounds` and `close_blocks_before_markers` in `src/devops_cli/roadmap/body_hash.py:330-414` locate job blocks with CommonMark rules.

A probe of the call sites, `rg -n "update_issue_body" src/devops_cli`, shows 4 call sites: `finding_issues.py:756`, `grade_check.py:1003`, `steps/infra_apply.py:253` and `infra/drift.py:136`. #11975 names the finding-issue path as proved and includes the grade-check acceptance; the change handles those 2 call sites and leaves the other 2 unchanged.

**Premise verdict:** holds

## Existing Tool Considered

The alternatives check of 2026-12-28 in the issue body gives verdict `none`: searches found no open tool that preserves marker blocks and takes a record lock when it rewrites a GitHub issue body. The project builds the fix in its own roadmap writer: about 6,000 tokens to build, about 2,000 tokens to keep and fix for each later change, and about 2 hours elapsed. The change reuses the existing store and the existing CommonMark block reader; it adds no dependency. Internal code deleted: none; the finding and grade-check writers change their body source and their write call, and the shared marker helper is new.
