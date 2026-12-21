## ADDED Requirements

### Requirement: The self-deliveries alert reads a counter that starts at zero with increase
The alert `RoadmapServiceSelfDeliveriesHigh` SHALL read its counter with `increase()` and no `offset` term, because the Service starts each label set at zero.

#### Scenario: A self-delivery burst on a new pod
- **WHEN** `promtool test rules` evaluates the self-delivery series of a pod that starts at 0 with 5 self deliveries for each write for 120 minutes
- **THEN** `RoadmapServiceSelfDeliveriesHigh` fires after 30 minutes

## REMOVED Requirements

### Requirement: Alerts read a counter that starts at zero with increase
**Reason**: `RoadmapServiceWebhooksRejected` is removed. The remaining alert `RoadmapServiceSelfDeliveriesHigh` keeps the `increase()` behavior in a requirement of its own.
**Migration**: No action for consumers. The Service keeps the counter `devops_cli_service_webhook_deliveries_total` and the alert `RoadmapServiceSelfDeliveriesHigh`.
