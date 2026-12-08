# Delta for service-dashboard-template

## ADDED Requirements

### Requirement: Optional latency panel on ServiceSpec
`ServiceSpec` SHALL accept boolean field `latency_panel` with default `true`, and `service_dashboard` SHALL omit the Latency panel and all latency histogram queries when `latency_panel` is `false` while keeping identical output when omitted.

#### Scenario: Latency panel omitted when false
- **WHEN** `service_dashboard` builds a `ServiceSpec` with `latency_panel=False`
- **THEN** the built dashboard contains no latency panel or latency histogram query, keeps Traffic, Errors, and Saturation under Golden signals, and passes `devops grafana dashboards lint`

#### Scenario: Omitting latency_panel keeps identical output
- **WHEN** `service_dashboard` builds a `ServiceSpec` without setting `latency_panel`
- **THEN** the built dashboard matches `latency_panel=True` byte-for-byte and passes `devops grafana dashboards lint`
