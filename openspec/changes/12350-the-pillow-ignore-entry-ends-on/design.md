# Design

## Context
`pyproject.toml:437-441` holds the `uv audit` ignore entry of GHSA-rr9w-vmjp-9cg9 with the comment `Expires 2027-01-03`. `devops scan report` collects the entries of `pyproject.toml` (`src/devops_cli/security/ignore_expiry.py:215`) through `evaluate_ignore_expiry` (`src/devops_cli/security/ignore_expiry.py:288`). It lists an entry that ends within 3 UTC days (`_WARNING_DAYS`, `src/devops_cli/security/ignore_expiry.py:15`) and sets exit code 1 when the entry ends within 1 UTC day or has ended (`src/devops_cli/security/ignore_expiry.py:49`).

## Goals / Non-Goals
Goals: keep `Static Analysis` green on 2027-01-02 and 2027-01-03, and record the new date and the owner decision on the open issue #10969.

Non-Goals: no change to the scan report, to `uv audit`, to the advisory database, or to the SECURITY.md rule. The bump of `pillow` and the removal of the entry are work of the open issue #10969.

## Decisions
- **Renew to 2027-01-05.** SECURITY.md:130 permits 3 more days for each renewal and at most 14 days in all. The first entry is of 2026-12-22 (commit `a72afca50` dated 2026-12-21 19:12 -0700, folder `openspec/changes/archive/2026-12-22-10968-uv-audit-ignore-pillow/`). 14 days after 2026-12-22 is 2027-01-05. Three more days from 2027-01-03 would be 2027-01-06, past the limit, so the renewal ends on the limit day.
- **Check the newest release before the edit.** SECURITY.md:130 requires a check for a released fix at each renewal. On 2027-01-01 `uv lock --upgrade-package pillow --dry-run` prints `No lockfile changes detected` and `uv.lock:2738` holds 13.0.0. If a fixed release exists when the implement agent runs (the issue records that the `main` branch of `pillow` holds the fix and plans a release for 2 January), SECURITY.md covers the bump and the deletion of the entry in this pull request, and the comment on #10969 records the release and the date that it was read.
- **One comment on #10969.** SECURITY.md:130 requires a comment on the tracking issue with the new expiry date, and SECURITY.md:132 requires the finding ID, the expiry date and the decision that the owner must make after 14 days: renew to a date that the owner names, or fix. One comment states the new date and that decision.

## Rejected alternatives
- **Renew to 2027-01-06.** Rejected: it is past 14 days from 2026-12-22, the limit of SECURITY.md:130, and the first entry folder is `openspec/changes/archive/2026-12-22-10968-uv-audit-ignore-pillow/`.
- **Bump `pillow` now.** Rejected: on 2027-01-01 `uv lock --upgrade-package pillow --dry-run` prints `No lockfile changes detected`, `uv.lock:2738` pins 13.0.0, and the advisory names 13.0.0 as the last affected version.
- **Add a test that asserts the date in `pyproject.toml`.** Rejected: docs/TESTING.md forbids a test of a value of a configuration file; `evaluate_ignore_expiry` already proves that the date reads correctly.

## Risks / Trade-offs
- If a fixed `pillow` release publishes before the work runs, renewal would hide the fix. Mitigation: the first task checks `uv lock --upgrade-package pillow --dry-run` and, on a newer release, bumps the lock and deletes the entry per SECURITY.md.
- From 2027-01-04 `devops scan report` exits 1 again. The acceptance covers 2027-01-02 and 2027-01-03; after 2027-01-05 the owner decides in #10969.

## Open Questions
None. The owner decision after 2027-01-05 is recorded in the open issue #10969.
