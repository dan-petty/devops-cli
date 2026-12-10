## MODIFIED Requirements

### Requirement: Error status on a failed row

A row whose runner raises an exception SHALL set `STATUS_CODE_ERROR` and `service.result="error"` on its `service.row <name>` span. A row that ends because the Service stops SHALL end its span with `service.result="stopped"`, a status that is not `STATUS_CODE_ERROR` and no `error` or `otel.status_code` attribute, and `run_due_jobs` SHALL raise the stop after the span ends.

#### Scenario: a failed row

- **WHEN** a due row runner raises an exception over `FakeCollector`
- **THEN** the exported `service.row <name>` span has `status_code == "STATUS_CODE_ERROR"` and `service.result == "error"`

#### Scenario: a stopped row

- **WHEN** the intake row runner raises `stop_before("the intake")` in `run_due_jobs` over `FakeCollector`
- **THEN** the exported `service.row intake` span has a status code that is not `STATUS_CODE_ERROR`, `service.result == "stopped"`, and no `error` or `otel.status_code` attribute
- **AND** `run_due_jobs` raises a `RoadmapRunError` for which `ended_by_stop` is true
