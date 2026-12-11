# Design: Review each sandbox exception on its date (#8542)

## Decisions

- Define `Reviewed` in `SECURITY.md` right before the control table as the next review date, matching the existing `Ignore Entry Renewal` flow where agents re-check evidence and ask the owner to renew or remove without self-renewing.
- Replace the stale `envFrom` / `#6518` wording in row 1 with the current per-container `secretKeyRef` layout documented in ADR 0061.
- Add `Sandbox Exception Review` to the `Security & Audits` section of `docs/ROUTINE_TASKS.md`.
