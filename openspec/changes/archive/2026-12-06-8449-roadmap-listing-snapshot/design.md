# Design: #8449

## Overview

Reuse the existing tiered listing snapshot (`intake_listing()`) in `_open_store` so interactive and CLI roadmap commands read incrementally after the first snapshot save. Reuse `decode_job_record` in a `field_validator("job_record", mode="before")` on `IssueRecord` so both shared Valkey snapshots and local snapshot files drop unknown record keys without altering `LISTING_SCHEMA_KEY`.

## Trade-offs

- **Choice**: Wire `intake_listing()` in `_open_store` and decode `job_record` inside `IssueRecord`. Preserves compatibility across releases removing keys while keeping all commands aligned with intake's snapshot.
- **Alternative**: Build a separate cache for `explain`. Rejected as duplicate caching/invalidation.
- **Alternative**: Hash all record keys into `LISTING_SCHEMA_KEY`. Rejected because any key removal would force full repository reloads everywhere.
