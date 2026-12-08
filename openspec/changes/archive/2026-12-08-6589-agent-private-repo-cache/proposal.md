# Proposal: #6589

## Why
The shared cache tests in `test_listing_shared.py` and `test_brain_issues.py` cover the `sweep` user and an empty user, but no test covers `valkey.username: "agent"` on a private repository.

## What Changes
- Add `test_a_private_repository_writes_no_shared_key_and_reads_github_under_agent_user` to `tests/roadmap/stores/test_listing_shared.py`.
- Add `test_an_entry_of_a_private_repository_stays_private_under_the_agent_user` to `tests/roadmap/stores/test_brain_issues.py`.

## Capabilities
- `project-brain/shared-cache`: Existing living specification already governs non-`sweep` ACL users; this change adds test coverage with no spec delta (`skip_specs: true`).

## Impact
- Adds two hermetic unit tests covering `valkey.username: "agent"` without modifying production code.

## Feasibility
- Confirmed `for_user` in `src/devops_cli/roadmap/stores/visibility.py:67-73` returns `Visibility.PUBLIC` only when `user == SWEEP_USER`.
- Confirmed `tests/roadmap/stores/test_listing_shared.py:465` and `tests/roadmap/stores/test_brain_issues.py:124` omit the `agent` ACL user.

## Existing Tool Considered
- None: tests extend the existing `FakeServer` and `GitHubApiFake` suites directly in project code.
