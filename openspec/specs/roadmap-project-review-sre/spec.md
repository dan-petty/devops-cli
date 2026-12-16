# roadmap-project-review-sre Specification

## Purpose

Define the SRE golden-signal, container capacity headroom, recorded toil, and Alertmanager silence-matching rules for the weekly project review (#7350).

## Requirements

### Requirement: SRE review includes golden signals, capacity headroom, toil, and Alertmanager silences
The weekly SRE project review SHALL collect the four golden signals (`latency`, `traffic`, `errors`, `saturation`), six container memory and CPU capacity facts, recorded toil counts across configured sources, and Alertmanager silence matching from `GET /api/v2/silences`.

#### Scenario: Full silence suppresses critical alert and partial silence triggers
- **WHEN** a critical alert fires for 60 minutes during the review window and Alertmanager returns silences from `/api/v2/silences`
- **THEN** a silence covering the full interval suppresses the incident trigger and records the silence ID, while a partial silence leaving at least 30 minutes uncovered triggers the incident

#### Scenario: Missing toil sources or unset toil_minutes state a reason instead of zero
- **WHEN** `roadmap.project_review.toil_minutes` is unset or a toil source fails to read
- **THEN** the toil review records a reason string and never substitutes `0` for the missing measure

#### Scenario: Listing reader counts pending person steps without exposing body
- **WHEN** `read_listing` serializes issue records whose body contains `Pending a person after the merge`
- **THEN** each serialized item holds integer `pending_person_count` and omits the `body` field

### Requirement: An Alertmanager that does not answer does not stop the SRE review
The SRE review SHALL record the silence read as a `SilenceReadFact` with status `error` and with the one-line reason of `ServiceRequestError`, and SHALL go on, when Alertmanager refuses the connection or answers with a failed status. The review SHALL then read each alert as unsilenced. It MUST NOT end with an unexpected error, and it SHALL send one request to Alertmanager.

#### Scenario: Alertmanager refuses the connection
- **WHEN** `uv run pytest -n 4 tests/roadmap/project_review/test_review_sre.py -k does_not_answer` runs a case where Alertmanager refuses the connection while Prometheus reports a critical alert that fires for 35 minutes
- **THEN** `evaluate_sre` returns the fact `silences` with status `error` and a reason that starts with `Alertmanager failed after 1 attempt in 0.0 s: ConnectError: Connection refused`, and the alert is triggered with no silence ID

#### Scenario: Alertmanager answers 503
- **WHEN** `uv run pytest -n 4 tests/roadmap/project_review/test_review_sre.py -k does_not_answer` runs a case where Alertmanager answers `GET /api/v2/silences` with HTTP 503
- **THEN** `evaluate_sre` returns the fact `silences` with status `error` and a reason that starts with `Alertmanager failed after 1 attempt in 0.0 s: HTTP 503 Service Unavailable`
