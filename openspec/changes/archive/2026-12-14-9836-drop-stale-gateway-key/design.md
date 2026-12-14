# Design: Report Unmanaged Live Keys Removed by Server-Side Apply

## Context

`SecretPlan.changed()` already computes `self.live.owned_keys - desired.keys() - self.live.foreign_keys` to detect keys that server-side apply will delete. `secret_line()` formatted only `plan.entries`, omitting those removed keys.

## Decisions

- Extract `SecretPlan.removed_keys()` returning a sorted tuple of removed key names so `changed()` and `secret_line()` share one source of truth.
- Format each removed key as `<key> (no row) would remove` when `preview=True` and `<key> (no row) removed` when `preview=False`, matching the existing `<key> (<source>) <state>` format and printing no value.
