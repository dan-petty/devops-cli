# Design

## Decisions
- Parse `Retry-After` headers through `urllib3.util.Retry.parse_retry_after` inside `devops_cli.core.retry_after`, catching `InvalidHeader`, `ValueError`, and `OverflowError` and clamping negative delays to `0.0`.
- Parameterize `ReadRetryPolicy` with `methods: frozenset[str] = SAFE_METHODS` and `statuses: frozenset[int] = _RETRY_STATUSES`, and sort set fields in `http.entry` pool keys.
- Use `ReadRetryPolicy(methods=IDEMPOTENT_METHODS)` on `CloudflareClient` and remove the ad-hoc `sleep` parameter.

## Rejected alternatives
- Keeping a local `email.utils` Retry-After parser: rejected because `urllib3` already handles RFC 9110 parsing and bounds cleanly.
