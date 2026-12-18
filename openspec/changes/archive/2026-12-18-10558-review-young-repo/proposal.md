# Proposal: #10558

## Why
The project review of 2026-12-18 12:07 UTC failed for `dan-petty/github-workflows`, week `2026-W48`: the repository has no first-parent commit at or before the start of the week, because its first commit is dated 2026-11-27. The selector lists weeks oldest first and keeps `due_limit` (1), so that week is first on each run. The weeks after it, for every repository, never start.

## What Changes
- `GitHubClient.get_repo_facts` reads the visibility and the creation time of a repository in one request. `get_repo_private` uses it.
- `select_due_weeks` skips a week that starts before the creation time of the repository.
- `collect_due_reviews` passes the creation time it read.

## Capabilities
- Modified: `roadmap-project-review-schedule` (due week selection).

## Impact
A repository that is younger than the lookback has no review for the week it was made in. Each later week runs as before. No extra request: the creation time comes with the visibility.

## Feasibility
Confirmed with the failed pod `project-review-1797595620-due-review-2673906442` (message of the error) and the first commit of the repository (2026-11-27). The existing test `test_an_unknown_tag_and_a_time_before_the_history_are_refused` states that a time before the history is refused on purpose, so the selection is the place to fix.

## Existing Tool Considered
None. The due selection is project code, and GitHub gives the creation time in the read that the code already makes.
