# Design

## Decisions

Build the dashboard in the test from a spec with the fields of the homelab table that the case
queries depend on. The test reads no file of another repository.

## Rejected alternatives

- Fill the query of each case from the dashboard: a case would then pass after its query changed.
