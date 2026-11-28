# Design

## Decisions
- Use `_fetch_remote(source, repo)` returning `"origin"` when `get_repo_origin_name(source)` matches `repo` (case-insensitively) and `CONST_GITHUB_CLONE_URL.format(repo=repo)` otherwise. Passing `"origin"` preserves same-repo offline tests and local bare remotes.
- When `remote != "origin"`, omit `origin/{facts.base_ref}` in `_base_revision` and fetch `facts.base_sha` directly from `remote` so a local checkout's `origin/main` cannot shadow the target repository's base commit.
- Introduce `_find_title_check(checks)` prioritizing exact `"Semantic PR title"` and falling back to check names ending in `" / Semantic PR title"` so reusable workflow jobs match without matching unrelated suffixes such as `"Other Semantic PR title"`.

## Rejected alternatives
- Adding a temporary git remote (`git remote add`) would mutate the caller's git config; fetching directly from the target URL matches existing commit-SHA fetch semantics without mutating remotes.
- Substring matching `"Semantic PR title"` anywhere in a check name would falsely accept unrelated checks whose names contain that phrase without a `" / "` job prefix.
