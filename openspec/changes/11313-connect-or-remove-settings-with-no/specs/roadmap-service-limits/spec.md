# Spec Delta

## REMOVED Requirements

### Requirement: A repository with no open work polls at the idle interval
**Reason**: `service.poll_interval_idle_seconds`, which the requirement names, has no reader: the merge that runs the reconcile sweep on a cluster schedule removed the poll loop of the Service, so no module gives a repository an idle or a normal poll interval. #11313 removes the setting with its sibling `service.poll_interval_seconds`.
**Migration**: No caller sets `service.poll_interval_idle_seconds`. The `service` section reads `extra="ignore"`, so a config file or a settings ConfigMap that holds the key loads and drops it. Clear the key from each live settings ConfigMap after the merge, and from a config file with `devops config unset service.poll_interval_idle_seconds`.
