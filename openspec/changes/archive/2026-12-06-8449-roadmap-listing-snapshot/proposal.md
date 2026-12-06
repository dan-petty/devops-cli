# Proposal: #8449

## Why

`_open_store` opens the roadmap store with no listing snapshot, so CLI commands like `devops roadmap explain` read the entire GitHub issue listing on every invocation. In addition, `IssueRecord` fails Pydantic validation when a snapshot contains a removed `job_record` key (such as `stage.restage`), causing both shared Valkey snapshots and local snapshot files to miss across releases.

## What Changes

- Update `_open_store` in `src/devops_cli/commands/roadmap_shared.py` to pass `listing=intake_listing()` to `get_roadmap_store`.
- Add a `field_validator("job_record", mode="before")` on `IssueRecord` in `src/devops_cli/roadmap/stores/store.py` using `decode_job_record` so unknown keys in snapshot records are discarded before validation.

## Capabilities

### Modified Capabilities

- `roadmap-explain`: Open roadmap command stores through `intake_listing()` so repeat runs query only issues changed since the snapshot watermark.
- `project-brain/shared-cache`: Discard unknown `job_record` keys on `IssueRecord` validation so shared and local snapshots stay readable across releases.

## Impact

- Code: `src/devops_cli/commands/roadmap_shared.py`, `src/devops_cli/roadmap/stores/store.py`.
- Tests: `tests/commands/test_roadmap_split.py`, `tests/roadmap/stores/test_listing_snapshot.py`, `tests/roadmap/stores/test_listing_shared.py`.

## Feasibility

Confirmed in `src/devops_cli/commands/roadmap_shared.py`, `src/devops_cli/commands/roadmap_jobs.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/stores/listing_snapshot.py`, and `src/devops_cli/roadmap/stores/listing_shared.py`.

## Existing Tool Considered

The alternatives check recorded `not-applicable` (`Tool: none found`). The change reuses existing `intake_listing()` and `decode_job_record`; estimated cost ~15k tokens and ~1 hour.
