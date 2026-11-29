## ADDED Requirements

### Requirement: Record each completed model call
The verify eval report SHALL record the result and the call index of each model call that the agent run of a case completes.

#### Scenario: A completed call is in the report
- **WHEN** the agent run of a case completes its first model call in `tests/roadmap/stage/test_roadmap_stage_verify_eval.py`
- **THEN** the report holds one record for that call with its call index and its result

### Requirement: Resume at the first call with no result
`devops roadmap eval verify --resume <report>` SHALL start the agent run of a case at the first model call that has no recorded result in the report.

#### Scenario: Resume after a completed first call
- **WHEN** a report holds a result for the first model call of a case and no result for the second call in `tests/roadmap/stage/test_roadmap_stage_verify_eval.py`
- **THEN** the run sends the second call first and sends no request for the first call

### Requirement: Name the read reset cause
When a model call fails with a connection reset in the read phase, the raised `AIClientError` MUST hold the phase, the class of the cause and the index of the call.

#### Scenario: A read reset names its call
- **WHEN** a fake agent model raises a connection reset in the read phase on the third model call of a case in `tests/roadmap/stage/test_roadmap_stage_verify_eval.py`
- **THEN** the error text holds `ModelConnectionError`, `phase read`, `ConnectionResetError` and `call 3`
