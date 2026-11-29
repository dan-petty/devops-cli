# Tasks

## 1. Tests first and remove custom api_pages / cache tests

Kind: implementation. Reads: `tests/commands/test_gh_cmd.py`, `tests/github/test_github_rate_limiter.py`, `tests/roadmap/stores/test_roadmap_github_store_paging.py`. Changes: `tests/commands/test_gh_cmd.py`, `tests/github/test_github_rate_limiter.py`, `tests/roadmap/stores/test_roadmap_github_store_paging.py`, `tests/github/test_github_api_pages.py`, `tests/module_durations.json`.

- [x] 1.1 Update `tests/commands/test_gh_cmd.py` with failing tests for `--slurp`, `--cache <duration>`, absent `--cache-ttl`, single-call ledger accounting for `--paginate`, uncached repeated `--cache 60m` `run_gh` calls, and agent write guard retention
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync pytest tests/commands/test_gh_cmd.py -k "api" -q`

## 2. Remove api_pages and rate_limiter response cache

Kind: implementation. Reads: `src/devops_cli/commands/gh.py`, `src/devops_cli/github/rate_limiter.py`, `src/devops_cli/github/projects.py`, `src/devops_cli/roadmap/release_feed.py`, `src/devops_cli/roadmap/stores/github_store.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/lang/en/help.py`. Changes: `src/devops_cli/github/api_pages.py`, `src/devops_cli/commands/gh.py`, `src/devops_cli/github/rate_limiter.py`, `src/devops_cli/github/projects.py`, `src/devops_cli/roadmap/release_feed.py`, `src/devops_cli/roadmap/stores/github_store.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/lang/en/help.py`.

- [x] 2.1 Delete `src/devops_cli/github/api_pages.py`, update `api_cmd` in `src/devops_cli/commands/gh.py`, and remove response caching from `rate_limiter.py` and its callers
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync pytest tests/commands/test_gh_cmd.py tests/github/test_github_rate_limiter.py tests/roadmap/stores/test_roadmap_github_store_paging.py -n auto -q`

## 3. Documentation and verification

Kind: docs. Reads: `docs/CLI_REFERENCE.md`, `docs/commands/gh.md`. Changes: `docs/CLI_REFERENCE.md`, `docs/commands/gh.md`.

- [x] 3.1 Regenerate CLI documentation and run static CI checks
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops docs generate && env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops ci --only lint,format,typecheck,security,docs`
