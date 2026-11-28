# Design

## Decisions

1. **Trigger removal in `brain_issues._refusal` on `shared is Visibility.PRIVATE`:** `cached_issue`, `remember_issue`, and `forget_issue` all route through `_refusal`. Running the removal there ensures any process without `SWEEP_USER` evicts existing shared keys for that repository at most once per private visibility answer window (tracked per repository against `visibility_generation()` and a TTL equal to `DEFAULT_BRAIN_VISIBILITY_TTL_SECONDS` on completion or `DEFAULT_BRAIN_VISIBILITY_FAILURE_TTL_SECONDS` on failure).
2. **Use `SCAN MATCH <prefix>:<repo.key>:* COUNT 500` followed by `UNLINK`:** Reuses `ValkeyCacheTier.scan` and `ValkeyCacheTier.unlink`. Each `SCAN` step unlinks found keys in that step if within the 5-second monotonic clock budget and 10,000-key limit. Any `SCAN` or `UNLINK` returning `None` (circuit breaker open or Valkey error) stops immediately without sending another command.
3. **Count `BrainWrite.REMOVED` once when keys are deleted:** Only when `removed > 0` does `brain_issues` call `count_write(BrainStore.ISSUE, BrainWrite.REMOVED)`. Budget trips count `VALKEY_CACHE_ERRORS_TOTAL` with `{"op": "scan", "error": ValkeyCacheError.BUDGET.value}`.
4. **Preserve startup-import isolation:** All `visibility`, `valkey.cache`, `valkey.tiered`, `telemetry.instruments`, and `core.clock` imports in `brain_issues.py` remain lazy inside functions so `cachetools` stays unloaded on CLI startup.

## Rejected alternatives

- **Remove keys from webhook deliveries:** `repository.private` changes do not emit `issues` webhook deliveries that the issue cache handler processes.
- **Maintain a per-repository index set of issue keys:** Adds extra Valkey writes and state divergence failure modes to every issue write when `SCAN` with `MATCH` already works cleanly within bounded cost.
- **Run an unbounded `SCAN` or `KEYS` command:** `KEYS` blocks Valkey across the keyspace and unbounded `SCAN` can stall issue reads.
