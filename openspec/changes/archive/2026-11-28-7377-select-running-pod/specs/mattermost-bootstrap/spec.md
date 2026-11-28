# mattermost-bootstrap Spec Delta

## ADDED Requirements

### Requirement: Running phase filter on pod lookups
Each `kubectl get pods` lookup in Mattermost bootstrap dry-run plans (`plan_k8s_bootstrap_mattermost`) and live pod resolution (`_resolve_mattermost_pod`) MUST pass `--field-selector=status.phase=Running`, and `_first_running_pod` SHALL skip `Succeeded` and `Failed` pods when selecting a `Running` pod.

#### Scenario: Dry-run plan and live resolution select a Running pod
- **WHEN** `plan_k8s_bootstrap_mattermost` plans pod discovery or `_first_running_pod` inspects a list starting with `Succeeded` or `Failed` pods followed by a `Running` pod
- **THEN** the planned argv includes `--field-selector=status.phase=Running` and `_first_running_pod` returns the `Running` pod name
