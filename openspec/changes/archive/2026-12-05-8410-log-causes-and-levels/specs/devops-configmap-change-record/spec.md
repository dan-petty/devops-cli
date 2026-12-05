## MODIFIED Requirements

### Requirement: INFO log record
`deploy-stack` SHALL emit one `configmap_changed` record at INFO on logger `devops_cli.k8s.configmap` for each successful apply that changes the data. The change of a ConfigMap is an event, not a degraded state. The OTel log bridge SHALL export the INFO records of this logger.

#### Scenario: One record through the OTel bridge
- **WHEN** A test attaches `OTelLoggingHandler` with a fake exporter and runs the apply path with one changed setting.
- **THEN** The exporter receives one record named `configmap_changed` with the severity INFO, the changed setting names, the template commit and the time.
