# Design

## Decisions
- Carry `multi_line: bool = False` directly on `KeyringSource` and `KeyringSourceModel` instead of hardcoding credential option names inside `secret_push.py`. Keeping the flag on the source definition keeps `secret_push.py` decoupled from specific credential keys and supports both built-in `CLUSTER_SECRETS` entries and TOML entries in `cluster-secrets.toml`.
- Keep `multi_line: bool = False` optional on `KeyringSource`, `KeyringSource.for_credential(..., *, multi_line: bool = False)`, and `KeyringSourceModel` so existing single-line entries need no edits.

## Rejected alternatives
- **Check a hardcoded set of option names in `_store_hint`**: Rejected because it duplicates credential metadata outside `cluster_secrets.py` and `cluster-secrets.toml` and drifts when new multi-line keys are added.
- **Read a flag dynamically from `CREDENTIALS`**: Rejected because `_store_hint` works on `KeyringSource` instances directly (including test sources not registered in `CREDENTIALS`) and the table loader owns `KeyringSource` construction.
