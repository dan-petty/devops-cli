# Proposal: #9124

## Why
The `onboard` row of the Service wrote its report over the body of #8949 on 2026-12-07T10:08Z. #8949 is a bug report that quoted the onboarding marker. `_find_open_onboarding_issue` (`src/devops_cli/github/onboard/service_onboard.py:162`) took the first open issue whose body held the marker anywhere, and a clean round would also close that issue.

## What Changes
- `starts_with_onboard_marker` in `src/devops_cli/roadmap/stores/store.py` holds the start-of-body rule of `is_onboarding_issue` (#8469).
- `_find_open_onboarding_issue` uses it, so the row edits and closes only an issue whose body starts with the marker.

## Capabilities
- `repos-onboard/service`: a new requirement "The onboard row edits no issue that quotes its marker".

## Impact
The row never writes to or closes a work item that quotes the marker. A repository whose only open issue quotes the marker gets its own onboarding issue when a row is actionable.

## Feasibility
The new test in `tests/github/onboard/test_service_onboard.py` fails on the base: the clean round posts a comment on the quoting issue and closes it.

## Existing Tool Considered
None applies: the fix reuses the rule that `is_onboarding_issue` already holds. Cost: about 40,000 tokens and 20 minutes.
