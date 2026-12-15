## ADDED Requirements

### Requirement: Service stage and alternatives submitters pause during maintenance

When `is_service_poll_paused()` returns True, `run_stage_round` (and `_submit`) in `stage_submit.py` and `run_alternatives_round` in `alternatives_submit.py` SHALL submit zero Argo Workflows, claim zero items, and call `api.create_workflow` zero times. When `is_service_poll_paused()` returns False after resume or TTL expiry, both submitters SHALL claim and submit due Workflows normally.

#### Scenario: Pause active stops stage and alternatives Workflow submission
- **WHEN** `is_service_poll_paused()` returns True and `run_stage_round` or `run_alternatives_round` runs with a due item
- **THEN** zero Workflows are created, zero items are claimed, and `api.create_workflow` is called zero times

#### Scenario: Resumed state submits due Workflows normally
- **WHEN** `is_service_poll_paused()` returns False after resume or TTL expiry
- **THEN** `run_stage_round` and `run_alternatives_round` submit due Workflows normally
