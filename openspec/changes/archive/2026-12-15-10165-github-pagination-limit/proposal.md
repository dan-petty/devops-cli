# Proposal: Raise GitHub paginated listing cap above 100 pages (#10165)

## Why

`dan-petty/devops-cli` crossed 10,000 combined issues and pull requests (10,165+ = 102+ pages at `per_page=100`). Because `DEFAULT_GH_MAX_PAGINATED_PAGES` was `100`, every full `state=all` listing (`roadmap-split`, cold snapshot bootstrap, and 24-hour full snapshot refreshes) failed with `GitHubUnreadError: The listing at GET /repos/dan-petty/devops-cli/issues?state=all&per_page=100 runs past 100 pages`, firing `RoadmapSplitNoSuccess`.

## What Changes

- Raise `DEFAULT_GH_MAX_PAGINATED_PAGES` in `src/devops_cli/config/defaults.py` from `100` to `500` (50,000 items at `per_page=100`), keeping the bounded runaway-chain guard while accommodating repositories above 10,000 items.
- Add a regression test in `tests/github/test_github_session.py` asserting that `GitHubSession.paginate()` with default `max_pages` completes a 105-page listing cleanly.

## Impact

- `src/devops_cli/config/defaults.py`
- `tests/github/test_github_session.py`
