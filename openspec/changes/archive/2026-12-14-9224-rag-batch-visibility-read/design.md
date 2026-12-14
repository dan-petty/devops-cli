# Design: #9224 — Batched per-owner GraphQL visibility read

## Context

- `run_ingest_pass` iterates configured repositories in `service.repos` order inside `repo_scope(repo)` so multi-owner GitHub Apps pick the right installation token.
- `ingest_repository` previously called `read_repo_visibility` (`gh api repos/{owner}/{name}`) on every repository.

## Decisions

1. **One batched GraphQL query per owner.** Group target `owner/name` repositories by `owner`. On the first repository of an owner, call `read_owner_visibilities` inside `repo_scope(repo)` using `graphql_args` with parameterized `$owner` and `$n0..$nk` variables querying `isPrivate`.
2. **Fail-closed default.** Any GraphQL command failure, raised exception, JSON decode error, or missing alias yields `private` so private repositories are never indexed or left marked `public`.
3. **Zero per-repo GitHub calls during a pass.** Pass the resolved `visibility` into `ingest_repository(..., visibility=...)`; `ingest_repository` still runs `update_points_visibility` whenever stored visibility differs.
4. **Honest table output.** Render skipped `IngestResult` rows as `unchanged` rather than `indexed` in `_render_ingest_results`.
