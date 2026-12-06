## ADDED Requirements

### Requirement: ReadRetryPolicy configures allowed HTTP methods, reply statuses, and order-independent pool keys
`ReadRetryPolicy` SHALL expose `methods` (defaulting to `SAFE_METHODS`) and `statuses` (defaulting to `_RETRY_STATUSES`), and `http_client` pool keys SHALL sort those set fields so equivalent policies share one pooled client. `CloudflareClient` SHALL delegate retries to `ReadRetryPolicy(methods=IDEMPOTENT_METHODS)`.

#### Scenario: Cloudflare retries GET and PUT on 503 but sends POST and 500 once
- **WHEN** `CloudflareClient` sends GET or PUT and gets 503, or sends POST on 503 or GET on 500
- **THEN** GET and PUT retry with `ReadRetryTransport`, while POST and 500 run one attempt

#### Scenario: Equivalent policies share a pool key
- **WHEN** two callers request `http_client` with equal `ReadRetryPolicy` instances constructed with different set insertion orders
- **THEN** both receive the same pooled client instance
