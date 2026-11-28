# Design

## Decisions
- Extend `_needs_restart` (`bool(plan.data()) and (plan.live is None or plan.changed())`) instead of changing `SecretPlan.changed()` to return `True` on `live is None`. Keeping `changed()` specific to live-Secret modifications preserves the existing behavior of `change_note` in `cluster_secret_push.py`, while letting both `execute_push` and `preview_restarts` (`--plan`) share one restart predicate.
- Update the dry-run condition string in `_plan_writes` (`f"the push creates or changes live {secret.ref}'s data"`) so `--dry-run` matches push execution.

## Rejected alternatives
- **Change `SecretPlan.changed()` to return `True` when `live is None`**: Causes `--plan` and `push` to emit `change_note` warnings intended for key rotations on initial creation.
- **Deploy `stakater/Reloader`**: Moves restarts out of `devops k8s push-secrets` and breaks `--plan`/`--dry-run` predictability.
