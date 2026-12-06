## ADDED Requirements

### Requirement: Trial start and end resolve one context for Namespace and Application calls
`start_trial` and `end_trial` SHALL resolve the Kubernetes context once via `resolve_context(context)` when applying or deleting resources and pass that context to both the Namespace helpers and the Application calls, while `apply_trial_namespace` and `delete_trial_namespace` forward their `context` argument directly to `build_kubectl_cmd`.

#### Scenario: Configured k8s.context reaches both start and end calls
- **WHEN** `start_trial` or `end_trial` runs with `context=None` while `k8s.context` is set to `prod`
- **THEN** `resolve_context` is called once and all Namespace and Application calls receive `prod`
