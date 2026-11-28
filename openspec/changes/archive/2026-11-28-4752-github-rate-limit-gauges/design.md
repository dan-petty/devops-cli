# Design: #4752 GitHub rate-limit gauges

## Context
Every GitHub REST and `gh` response and every `GET /rate_limit` refresh already converges on `GitHubRateLimiter.update_quota` in `src/devops_cli/github/rate_limiter.py`. Two upstream paths need minor header-extraction additions:
1. `_process_header_metrics` and `_extract_header_ratelimit` in `rate_limiter.py` parse `x-ratelimit-remaining`, `x-ratelimit-limit`, `x-ratelimit-used`, and `x-ratelimit-reset`, but do not parse `x-ratelimit-resource`.
2. `charge_response` in `session_transport.py` uses `gidgethub.sansio.RateLimit.from_http(headers)`, which returns `None` when `x-ratelimit-reset` is missing and does not extract `x-ratelimit-used`.

## Decisions
- **One shared header parser table**: Share `_HEADER_PARSERS` in `rate_limiter.py` across header-line parsing (`_process_header_metrics`) and mapping-based HTTP header parsing (`parse_rate_limit_headers` used by `charge_response`). Both paths accept full or partial header sets (even when `x-ratelimit-reset` or `x-ratelimit-used` is absent) and pass the resolved `x-ratelimit-resource` fallback to the request's default resource.
- **Direct `emit()` per gauge**: `update_quota` accepts optional `remaining: int | None = None`, updates `QuotaState` for whichever fields are non-`None`, and calls `emit(GITHUB_RATE_LIMIT_..., value, {"resource": subcommand})` directly for each non-`None` field. Calling `emit` with the constant symbol preserves the AST instrument invariant check in `tests/telemetry/test_telemetry_instruments.py`.
- **Dashboard panel**: Add `"GitHub rate limit: used and limit by resource"` (`id: 67`, `gridPos: {h: 8, w: 24, x: 0, y: 66}`) in the `"GitHub API"` row of `k8s/devops/dashboards/devops-cli.json` reading `max by (resource) (last_over_time(devops_cli_github_rate_limit_used{job=~"$job"}[$__range]))` and `max by (resource) (last_over_time(devops_cli_github_rate_limit_limit{job=~"$job"}[$__range]))`.

## Risks
- An absent header (`None`) never clears or overwrites a previously reported `QuotaState` field or gauge series value; headerless responses call neither `update_quota` nor `emit`.
