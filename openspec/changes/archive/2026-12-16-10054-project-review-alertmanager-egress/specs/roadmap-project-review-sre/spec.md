## ADDED Requirements

### Requirement: An Alertmanager that does not answer does not stop the SRE review
The SRE review SHALL record the silence read as a `SilenceReadFact` with status `error` and with the one-line reason of `ServiceRequestError`, and SHALL go on, when Alertmanager refuses the connection or answers with a failed status. The review SHALL then read each alert as unsilenced. It MUST NOT end with an unexpected error, and it SHALL send one request to Alertmanager.

#### Scenario: Alertmanager refuses the connection
- **WHEN** `uv run pytest -n 4 tests/roadmap/project_review/test_review_sre.py -k does_not_answer` runs a case where Alertmanager refuses the connection while Prometheus reports a critical alert that fires for 35 minutes
- **THEN** `evaluate_sre` returns the fact `silences` with status `error` and a reason that starts with `Alertmanager failed after 1 attempt in 0.0 s: ConnectError: Connection refused`, and the alert is triggered with no silence ID

#### Scenario: Alertmanager answers 503
- **WHEN** `uv run pytest -n 4 tests/roadmap/project_review/test_review_sre.py -k does_not_answer` runs a case where Alertmanager answers `GET /api/v2/silences` with HTTP 503
- **THEN** `evaluate_sre` returns the fact `silences` with status `error` and a reason that starts with `Alertmanager failed after 1 attempt in 0.0 s: HTTP 503 Service Unavailable`
