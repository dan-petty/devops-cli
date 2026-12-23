# Design

## Decisions
- Keep `roadmap:v1:brain-*` read-only for `sweep` and unlink those keys via `brain_client` built with `roadmap_state_client_as("brain", brain_password)`, matching `brain_sync.py`.
- Grant `sweep` only `~roadmap:v1:absent:*` (the hashed waiting key prefix), keeping the rest of the ACL minimal.
- Run cleanup once at the end of `sweep_cmd` only when `--repo` is empty, and catch/log any failure so row results are unaffected.

## Rejected alternatives
- **Give `sweep` write access to `roadmap:v1:brain-*`.** Rejected because `sweep` already receives `DEVOPS_CLI_ROADMAP_STATE_BRAIN_PASSWORD` and brain keys should keep least-privilege ownership.
- **Run cleanup on `sweep_cmd --repo`.** Rejected because a single-repository sweep does not represent the full configured set.
