# Design

## Decisions
- Define `CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER = "<!-- devops roadmap onboard end -->"` and place it after `closed_body(...)` so an open fence in the report never swallows the end marker or subsequent job blocks.
- When updating an existing issue, extract the job's own text up through `CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER` when present, keeping all text after that marker (including person text and job blocks); if the marker is absent on an existing issue, split at `_own_text_and_job_blocks` and migrate by writing the end marker on the next report change, comparing fence-closed text so open fences cause no spurious rewrite.
- Execute updates through `GitHubRoadmapStore.write_issue_body` using a `GhRunner` adapter backed by `session.rest` so the store's `_JOB_RECORD_LOCK` and fresh `GET` before `PATCH` preserve concurrent record marks while preserving `GitHubSession` token scoping and HTTP test observability.

## Rejected alternatives
- Diffing heuristics to detect person text without an end marker: rejected because a person line matching previous report wording can be misclassified.
- Acquiring `_JOB_RECORD_LOCK` directly around `_find_open_onboarding_issue`: rejected because the lock is per-process and leaves cross-process writes stale.
