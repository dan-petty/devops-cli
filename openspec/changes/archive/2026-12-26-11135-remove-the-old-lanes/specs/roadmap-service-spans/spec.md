## RENAMED Requirements

- FROM: `### Requirement: Lane round steps emit child spans and histogram seconds`
- TO: `### Requirement: The steps of a round emit child spans and histogram seconds`

## MODIFIED Requirements

### Requirement: The steps of a round emit child spans and histogram seconds
A round SHALL wrap `changes`, `newest_issue` and `comment_stamps` in child spans `service.step <step>` and emit `devops_cli_roadmap_step_seconds` with `row="round"`. `IncrementalListing.read` SHALL open `roadmap.listing read` with `repository`, `mode`, `issue_count`, and `lock_wait_seconds` and emit `listing` under `row="round"` outside a row and the row name inside a row.

#### Scenario: A listing read outside and inside a row
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_service_idle.py` reads an incremental listing outside a row and inside the row `intake` over `FakeCollector`
- **THEN** `roadmap.listing read` carries its four attributes, `devops_cli_roadmap_step_seconds` has one sample with the row `round` and one with the row `intake`, and `open_items` sends no `state=open` request
