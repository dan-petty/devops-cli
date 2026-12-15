# Design: Add read-only roadmap:pause selector to sweep ACL (#10142)

## Context

`agent` and `brain` already carry `%R~roadmap:pause` in `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` (`#8979`) so scheduled runs honor maintenance pauses without holding write permission on the pause key. `roadmap-resolve` runs as `sweep` and passes `--skip-if-paused`, so `sweep` also needs `%R~roadmap:pause`.

## Decisions

1. Append `%R~roadmap:pause` to the `user sweep` line of `ROADMAP_STATE_VALKEY_ACL_TEMPLATE`, keeping `sweep` strictly read-only on `roadmap:pause`.
2. Re-record `tests/fixtures/valkey/recorded_acl_exchanges.json` from a clean `valkey-server` instance loaded with the updated `acl_file()` and add the `sweep_reads_the_pause` contract scenario verifying read success and write refusal (`NOPERM`).
