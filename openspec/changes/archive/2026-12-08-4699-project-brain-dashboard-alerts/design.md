# Design

## Decisions

- **Separate `configMapGenerator` entry (`grafana-project-brain-dashboard`)**: Keeps the dashboard ConfigMap well under the 262,144-byte annotation limit.
- **`_VALKEY_SERIES_DASHBOARDS` allowlist in `tests/telemetry/test_telemetry_instruments.py`**: Lets `project-brain.json` query `redis_` Valkey exporter series while enforcing that every `devops_cli_*` query names a declared instrument.
- **Job selectors and sparse counter form in alerts**: Upkeep alerts match `job="roadmap-brain"`, sync/read alerts match `job=~"roadmap-service|roadmap-.+"`, and counter alerts use `(last_over_time(s[w]) unless last_over_time(s[w]) offset w) or increase(s[w])` to capture single-sample CronWorkflow runs and pod restarts.
- **Valkey eviction scope**: Graph `redis_evicted_keys_total` for `namespace="llm"` (`valkey-devops`) only, with no eviction alert (`valkey-roadmap` runs `noeviction`; `BrainValkeyFallback` monitors the user-facing impact).

## Rejected alternatives

- **Including `#4693` spend/proposal panels and `BrainSpendHigh`**: Deferred to `#4693`, whose counters do not yet exist in `instruments.py`.
- **Adding drift panels (`devops docs drift`)**: Excluded because `#4920` closed as not planned.
