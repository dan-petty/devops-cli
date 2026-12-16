## ADDED Requirements

### Requirement: A failed Alertmanager read raises ServiceRequestError
`fetch_alertmanager_state` and `fetch_alertmanager_silences` SHALL raise `ServiceRequestError`, with the error code `SERVICE_REQUEST_ERROR` and exit status 1, when Alertmanager refuses the connection or answers a read with a failed status. The message SHALL name the service `Alertmanager`, the attempts, the HTTP status or the network error, and the setting `roadmap.incident.alertmanager_url`. No raw `httpx2` error SHALL leave either function.

#### Scenario: A read of alerts or silences fails
- **WHEN** `uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py -k alertmanager_read_that_fails` runs a refused connection and a 503 reply for the alerts read and for the silences read
- **THEN** each case raises `ServiceRequestError` with the code `SERVICE_REQUEST_ERROR`, exit status 1, the service `Alertmanager` and 1 attempt, and the message holds `roadmap.incident.alertmanager_url`
