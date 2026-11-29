# Proposal: #7501

## Why
`devops gh api` reads REST pages itself (`src/devops_cli/github/api_pages.py`) and keeps its own response cache in `src/devops_cli/github/rate_limiter.py` behind `--cache` and `--cache-ttl`. This adds ~400 lines that broke repeatedly across multiple issues only to count each paginated page as one request in the pacing ledger. `gh api` natively supports `--paginate`, `--slurp`, `--jq`, and `--cache <duration>`.

## What Changes
- Delete `src/devops_cli/github/api_pages.py` and `tests/github/test_github_api_pages.py`, and remove `_api_pages_through_session` and `reads_through_session` from `src/devops_cli/commands/gh.py`.
- Pass `--paginate`, `--slurp`, `--jq`, and `--cache <duration>` directly through `devops gh api` to `gh api` (keeping the agent write guard and pacing ledger), and remove the custom `--cache-ttl` option.
- Remove the GitHub CLI response cache (`_CacheEntry`, `get_cached`, `set_cached`, `clear_cache`, `prune_expired_cache`, disk cache helpers, `should_cache`, `is_cacheable_api_call`, `_check_cached_result`, `use_cache`, `cache_ttl`, `DEFAULT_GH_CACHE_TTL_SECONDS`) from `src/devops_cli/github/rate_limiter.py`, callers, `src/devops_cli/config/defaults.py`, and tests.
- Regenerate `docs/CLI_REFERENCE.md` and `docs/commands/gh.md` with the updated `devops gh api` signature.

## Capabilities
### New Capabilities
- `gh-api-native-cli`: Pass `--paginate`, `--slurp`, `--cache <duration>`, and `--jq` directly from `devops gh api` to `gh api`, keeping the agent write guard and single-call pacing ledger without Python page printing or response caching.

## Impact
- Removes ~400 lines of custom pagination and response caching code (`api_pages.py` and `rate_limiter.py` response cache).
- Each `devops gh api --paginate` call counts as one request in the pacing ledger rather than one per page.
- `run_gh` no longer caches answers across repeated calls.

## Feasibility
Confirmed against `src/devops_cli/github/api_pages.py`, `src/devops_cli/commands/gh.py`, `src/devops_cli/github/rate_limiter.py`, `src/devops_cli/roadmap/stores/github_store.py`, `src/devops_cli/github/projects.py`, `src/devops_cli/roadmap/release_feed.py`, and `tests/commands/test_gh_cmd.py`.

## Existing Tool Considered
Alternatives check recorded `not-applicable` for this refactor. The open maintained tool covering pagination, slurp, jq, and HTTP caching is GitHub CLI `gh api` (MIT, v2.106.0), accepting coarser single-call pacing in the ledger.
