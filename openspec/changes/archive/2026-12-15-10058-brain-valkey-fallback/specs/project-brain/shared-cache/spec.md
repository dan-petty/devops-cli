## ADDED Requirements

### Requirement: Unconfigured or disabled shared tier counts source rather than fallback
When `shared_cache_tier()` returns `None` because `valkey.url` is unset or the process explicitly disabled the shared tier (such as an ADR-0061 `agent` phase guarded by `require_agent_no_github_credentials()`), a cold `TieredMapping` read SHALL send no Valkey command and SHALL count `BrainRead.SOURCE` rather than `BrainRead.FALLBACK`. A failed tier build (`shared_cache_tier_failed()`) or open circuit breaker SHALL continue to count `BrainRead.FALLBACK`.

#### Scenario: Disabled tier and agent phase guard count source with zero Valkey errors
- **WHEN** `valkey.url` is unset, `install_shared_cache_tier(None)` is called, or `require_agent_no_github_credentials()` runs before a `TieredMapping` miss
- **THEN** zero Valkey commands are sent, zero `devops_cli_valkey_cache_errors_total` samples are emitted, and `devops_cli_brain_reads_total{store="fact",result="source"}` rises without `result="fallback"`

#### Scenario: Invalid valkey.url still counts fallback
- **WHEN** `valkey.url` holds an invalid URL so `_configured_cache_tier` raises `ConfigurationError`
- **THEN** a `TieredMapping` miss counts `devops_cli_brain_reads_total{store="fact",result="fallback"}`
