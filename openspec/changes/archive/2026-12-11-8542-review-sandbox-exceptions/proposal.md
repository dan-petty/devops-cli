# Proposal: Review each sandbox exception on its date (#8542)

## Why

The control table in `SECURITY.md` ("Dedicated Development Resources and Sandboxes") gives each exception a `Reviewed` date without defining whether it is the last review or the next review date, and `docs/ROUTINE_TASKS.md` has no routine to review due rows. Row 1 also still describes the retired `envFrom` Secret mount instead of the per-container `secretKeyRef` layout (ADR 0061).

## What Changes

- State in `SECURITY.md` before the control table that `Reviewed` is the date of the next review of the exception and is never before `Approved by`, and that agents comment on the tracking issue without renewing the exception.
- Update row 1 of the control table in `SECURITY.md` to reflect the current per-container `secretKeyRef` Secret exposure (ADR 0061).
- Add the `Sandbox Exception Review` row under `Security & Audits` in `docs/ROUTINE_TASKS.md`.

## Existing Tool Considered

Documentation-only update (`alternatives: not-applicable`). Verified with `pytest tests/invariants/test_agents_md.py` and `devops docs check`.

## Impact

- Affected files: `SECURITY.md`, `docs/ROUTINE_TASKS.md`
