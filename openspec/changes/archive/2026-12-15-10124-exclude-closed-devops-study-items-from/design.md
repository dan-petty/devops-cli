# Design

## Decisions

- Filter `devops-study` records by `issue.state == "open"` in a dedicated helper `_collect_open_study_decisions(snapshot)` inside `src/devops_cli/roadmap/project_review/self_improvement.py`, called by `_collect_owner_decisions`.
  - Proof: `_collect_open_issue_decisions` (`self_improvement.py:242-269`) already uses `not issue.pull_request and issue.state == "open"` for open issue decisions; extracting `_collect_open_study_decisions` keeps `_collect_owner_decisions` below the Ruff `C901` complexity cap of 10 and `PLR1702` nesting cap of 4 (`pyproject.toml`).
- Keep `study_lines(snapshot)` in `src/devops_cli/roadmap/project_review/readers.py:389-398` unchanged.
  - Proof: `openspec/specs/roadmap-study-lines/spec.md:23-28` requires `study_lines(snapshot)` to return the study line of each issue in a recorded `ListingSnapshot` with zero GitHub requests, and `tests/roadmap/project_review/test_review_readers.py:894-944` asserts that contract.

## Rejected alternatives

- Filter closed issues inside `study_lines(snapshot)` (`src/devops_cli/roadmap/project_review/readers.py:389-398`): rejected because `openspec/specs/roadmap-study-lines/spec.md:24` specifies that `study_lines` returns the study line of each issue in the snapshot, and other readers may inspect historical studies on closed issues.
- Add inline state filtering inside `_collect_owner_decisions` (`src/devops_cli/roadmap/project_review/self_improvement.py:272-320`): rejected because `_collect_owner_decisions` already has McCabe complexity 9 across four loops (`C901` limit is 10 in `pyproject.toml`), so adding a comprehension filter and guard pushes it over the complexity cap.
