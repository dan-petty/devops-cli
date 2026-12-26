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

### Requirement: The SRE error timeline reads the namespaces of the review
The SRE section SHALL read the Loki error lines of the namespaces of the review only. With no namespace, it SHALL send no Loki read, and `incident.error_log_reason` SHALL give the reason. No read SHALL use a matcher of all namespaces.

#### Scenario: The SRE timeline reads the namespaces of the review
- **WHEN** the namespaces of the review are `devops` and `llm`
- **THEN** the Loki query of the SRE timeline is `{namespace=~"devops|llm"} |~ "(?i)error"`

#### Scenario: No namespace skips the error lines with a reason
- **WHEN** the review has no namespace, because no namespace carries the labels or because the read of the labels failed
- **THEN** the SRE section sends no Loki request, no timeline entry has the source `error_log`, and `incident.error_log_reason` holds the reason or the error of the read

### Requirement: The Service memory counts each container one time
The project review SHALL give the memory saturation of the Service as the highest peak of one container against its limit, and the memory use of the Service as the highest total of all containers at one time of the window. A second series of a restarted container MUST NOT add to either value. A pod that ended before another pod started MUST NOT add to the memory use.

#### Scenario: A restart and a rollout in the window
- **WHEN** a pod uses 90 bytes and ends, then one pod uses 100 bytes, restarts with another `id` and uses 80 bytes, a second pod uses 40 bytes beside it, and each limit is 200 bytes
- **THEN** the saturation is 0.5 and the memory use is 140 bytes, in the catalog and in the SRE section
