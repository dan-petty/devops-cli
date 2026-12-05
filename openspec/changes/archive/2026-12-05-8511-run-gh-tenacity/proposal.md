# Proposal: #8511

## Why

`run_gh` retries a rate-limited `gh` command with a hand-written attempt loop. The rate limiter also reads each line of stdout and stderr as a header in the form `name: value`. Thus an issue body, a CI log or the text of `--jq .body` can change the rate-limit ledger. The Retry-After wait reads the same line scan and a second regex on stderr text that no source shows `gh` writes. Four parsers of JSON from `gh` output guess the first bracket, and the store keeps its own parser of `gh api --include` output.

## What Changes

- `run_gh` runs its attempts through `tenacity.Retrying`, built on each call. The retry rule, the wait order, the hold on each rate-limited attempt, the refusal of a wait past `max_rate_limit_wait`, the exit status 124 on a timeout and the last result stay as they are.
- Each retry logs at INFO. The last failed attempt logs once at WARNING.
- `parse_gh_include_output` parses `gh api --include` output into a status line, headers and a body. `GitHubRoadmapStore` uses it too.
- `GhApiArgs` has an `include` flag. Only the headers of `gh api --include` output change the ledger. A line of any other stdout or of stderr changes no value.
- `extract_retry_after` and `calculate_backoff_delay` read the Retry-After value from the headers. The stderr regex is deleted.
- `extract_json_payload` is deleted. `json.loads` parses each payload in `rate_limiter.py` and `projects.py`.
- The `session_transport` docstring names `httpx2.ConnectError` and `httpx2.ConnectTimeout` as lost connections.

## Capabilities

### Modified Capabilities

- `github-api-metrics`: the `gh` throttle scenario and the rate-limit gauge requirement name the output of `gh api --include`. Two requirements state that only include headers change the ledger and that each retry and the last failure have a log level.

## Impact

- A `gh` command other than `gh api --include` no longer updates the ledger from header-like text. The quota of such a command comes from the GraphQL `rateLimit` field and from the `GET /rate_limit` refresh.
- A Retry-After text on stderr no longer sets the wait.
- `devops k8s bootstrap-mattermost` is not part of this change. #8731 holds the mattermost steps.

## Feasibility

- `git grep -n extract_json_payload src` on `origin/main` finds the definition, 8 calls in `projects.py` and 2 in `rate_limiter.py`.
- `tenacity` 9.1.4 is pinned in `pyproject.toml`. Its `Retrying` runs the wait before the stop check, so the last attempt holds the identity as the old loop did.
- `tests/github/test_github_rate_limiter.py` covers `devops gh api rate_limit -i` with a fake `gh` answer.

## Existing Tool Considered

The alternatives check of 2026-12-05 records `not-applicable` for a refactor with no model call. The change uses `tenacity` for the retries, `email.parser.HeaderParser` for the headers and `json.loads` for the payloads. It builds no retry library and no parser.
