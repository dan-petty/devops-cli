# Design

## Decisions
- The marks are read in a hook that runs before the fixtures, because a session-scoped fixture such as `stage_repo_template` sets up inside the first test that asks for it.
- The fixture `configure_edge_markers` stays: it reads the marks again and clears them after the test.
- A module-level mark covers a file where each test needs real git. The move of helpers to `git_fake` is a separate item.

## Rejected alternatives
- Keep the implicit allowance: it hides each real git start.
- Give `stage_repo_template` function scope: each test would start 11 git processes.
