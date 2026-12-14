## ADDED Requirements

### Requirement: Lane round steps emit child spans and histogram seconds
A lane round SHALL wrap `changes`, `newest_issue`, `comment_stamps`, and `idle_check` in child spans `service.step <step>` under `service.job` and emit `devops_cli_roadmap_step_seconds` with `row="round"` and `lane`. `IncrementalListing.read` SHALL open `roadmap.listing read` with `repository`, `mode`, `issue_count`, and `lock_wait_seconds` and emit `listing` under `row="round"` outside a row and the row name inside a row.

#### Scenario: Intake round exports step spans and listing reuse
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_service_idle.py` runs an intake-lane round with an incremental listing over `FakeCollector`
- **THEN** all four `service.step *` child spans nest under `service.job`, `roadmap.listing read` carries its four attributes, `devops_cli_roadmap_step_seconds` carries `lane="intake"`, and `open_items` sends no `state=open` request
