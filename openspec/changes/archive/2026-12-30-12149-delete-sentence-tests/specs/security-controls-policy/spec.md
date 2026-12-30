# Spec Delta

## REMOVED Requirements

### Requirement: Security section for dedicated resources and sandboxes
**Reason**: The requirement asks for four lead-ins and for the names of the resources in `SECURITY.md`. No program reads these words. The control table is a record that a test reads, and it stays.
**Migration**: The requirement `Control table of the security section` holds the section and the header of its table. `Control table row fields` and `Review date format` hold the rows.

## ADDED Requirements

### Requirement: Control table of the security section
`SECURITY.md` SHALL hold a top-level section `Dedicated Development Resources and Sandboxes` (anchor `#dedicated-development-resources-and-sandboxes`) that holds the control table with the header `Control`, `Scope`, `Compensating control`, `Evidence`, `Approved by` and `Reviewed`.

#### Scenario: The table of the document is read
- **WHEN** `uv run pytest tests/invariants/test_agents_md.py` reads the control table of `SECURITY.md`.
- **THEN** the test passes only when `SECURITY.md` holds one table with the header `Control | Scope | Compensating control | Evidence | Approved by | Reviewed`, and each data row of the table is complete.
