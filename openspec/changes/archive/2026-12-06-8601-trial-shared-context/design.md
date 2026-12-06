# Design

## Decisions
- Call `resolve_context(context)` once inside the non-dry-run branch of `start_trial` and pass `resolved_context` to `apply_trial_namespace` and `get_argo_crd_service`.
- Call `resolve_context(context)` once inside the non-dry-run branch of `end_trial` and pass `resolved_context` to `build_kubectl_cmd` and `delete_trial_namespace`.
- Leave `apply_trial_namespace` and `delete_trial_namespace` forwarding `context` directly to `build_kubectl_cmd` with no second resolution call.

## Rejected alternatives
- Calling `resolve_context` inside `apply_trial_namespace` and `delete_trial_namespace`: repeats context resolution in each helper and risks disagreement within one command run.
