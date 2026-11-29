# Design

## Decisions

1. **Reuse `_read_json(["get", "namespace", ...])` via `_namespace_state`**:
   Instead of adding another `kubectl get namespace` call, replace `_enforces_restricted` with `_namespace_state(namespace, context) -> tuple[bool, str | None]`, returning whether `pod-security.kubernetes.io/enforce == restricted` and `_tracked_application(found)`.
2. **Pause the namespace Application only when `baseline_window` is `True`**:
   Include the namespace tracking Application in `applications` passed to `_pause_order` only when `baseline_window` is active. Moves without `--allow-baseline` (or on non-`restricted` namespaces) never modify namespace labels and therefore do not need to pause shared namespace-provisioning Applications such as `base`.

## Rejected alternatives

- **Always include the namespace-tracking Application in `applications` for every move**:
  Rejected in `plan_volume_move` (`src/devops_cli/k8s/volume_move.py`), because a normal move (`baseline_window=False`) does not change `Namespace` metadata and pausing shared namespace Applications (`base`) unnecessarily blocks sync across all namespaces they manage.
- **Require operators to add sibling child Applications such as `base` to `argocd.root_applications`**:
  Rejected in `src/devops_cli/config/settings.py`, because `argocd.root_applications` holds root app-of-apps entries (`bootstrap`, `cluster`), whereas tracking annotations identify which child Application owns a specific Kubernetes resource.
