## MODIFIED Requirements

### Requirement: Schedule redeliver row and expose unresolved gauge
The roadmap sweep SHALL run `redeliver` as a no-clone row in `NO_MODEL_ROWS` (`first_run_due` true, interval `DEFAULT_ROADMAP_REDELIVER_INTERVAL_MINUTES = 7`), send `devops_cli_service_webhook_unresolved_deliveries` over OTLP with the pending count (0 on 404 or empty list), and chart it on the telemetry dashboard.

#### Scenario: No App webhook returns 404
- **WHEN** `GET /app/hook/deliveries` returns HTTP 404 or an empty list
- **THEN** the row returns cleanly without sending redelivery requests and sends `devops_cli_service_webhook_unresolved_deliveries` with the value 0
