# Design

## Decisions
- Delete `src/devops_cli/github/api_pages.py` and send every `devops gh api` call (including `--paginate`, `--slurp`, `--jq`, and `--cache <duration>`) directly to `gh api` via `run_gh`.
- Change `devops gh api`'s `--cache` option from `bool` (plus `--cache-ttl`) to `str | None` (`--cache <duration>`) matching `gh api --cache`, and remove `--cache-ttl`.
- Delete all response-cache state and helpers from `src/devops_cli/github/rate_limiter.py`, `use_cache`/`cache_ttl` from `run_gh` and its callers (`commands/gh.py`, `github/projects.py`, `roadmap/release_feed.py`, `roadmap/stores/github_store.py`), and `DEFAULT_GH_CACHE_TTL_SECONDS` from `config/defaults.py`.
- Keep the agent write guard (`require_gh_api_argv_access`) and one-request-per-call pacing ledger in `run_gh`.

## Rejected alternatives
- Keep `use_cache` / `cache_ttl` as unused compatibility parameters on `run_gh`: rejected because unused parameters silently mislead callers.
- Keep session-backed REST pagination for unflagged GET calls: rejected because the issue explicitly removes `api_pages.py` and accepts single-call pacing metrics for `gh api --paginate`.
