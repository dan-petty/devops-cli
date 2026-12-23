# kured-service-alerts Specification

## Purpose

Suppress `RoadmapServiceRestarted` and `RoadmapServiceWebhookDeliveriesFailed` during planned kured node reboots.

## Requirements

### Requirement: kured locks suppress planned Roadmap Service reboot alerts
`RoadmapServiceRestarted` SHALL exclude Service pods running on the node holding the `kured` reboot lock (`annotation_weave_works_kured_node_lock`), while still firing for restarts on unlocked nodes. `RoadmapServiceWebhookDeliveriesFailed` SHALL be suppressed while a `kured` lock was active within the last 15 minutes and SHALL still fire immediately outside that window.

#### Scenario: Restart on locked node is suppressed while unlocked node fires
- **WHEN** `roadmap-service` pods on `node-a` (holding the kured lock) and `node-b` (unlocked) both restart
- **THEN** `RoadmapServiceRestarted` fires only for the pod on `node-b`

#### Scenario: Webhook failure alert is suppressed during 15m kured window
- **WHEN** `devops_cli_service_webhook_delivery_failures` is above 5 while kured held a lock within the last 15 minutes
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` does not fire until 15 minutes after the lock clears
