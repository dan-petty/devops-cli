# Spec Delta

## REMOVED Requirements

### Requirement: A poll that raises an error does not end the poll loop
**Reason**: `service.poll_interval_seconds`, which the requirement names, has no reader and #11313 removes it. The Service runs no poll loop: `src/devops_cli/server/service.py` starts `_probe_loop` and `_hold_rows` only, and the message `MESSAGES.serve.poll_failed` has no caller.
**Migration**: No caller sets `service.poll_interval_seconds`. The `service` section reads `extra="ignore"`, so a config file or a settings ConfigMap that holds the key loads and drops it. Clear the key from each live settings ConfigMap after the merge, and from a config file with `devops config unset service.poll_interval_seconds`.
