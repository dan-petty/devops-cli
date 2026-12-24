# Design

## Context

See `proposal.md` - Why. `pyproject.toml` holds one `ignore-until-fixed` entry in `[tool.uv.audit]` (lines 422-431). `uv audit` reads the finding ID only and holds no expiry date for it. `devops scan report` reads the comment above the entry and matches `\bexpires:?\s+(\d{4}-\d{2}-\d{2})\b` case-insensitively (`src/devops_cli/security/ignore_expiry.py:27-29`, `_read_uv_audit_ignores` at `src/devops_cli/security/ignore_expiry.py:215`), then takes the first `#<number>` as the tracking issue.

## Goals / Non-Goals

**Goals:**
- Move the expiry date of `GHSA-rr9w-vmjp-9cg9` from 2026-12-25 to 2026-12-28.
- Keep the finding ID, the package, the pinned version, the advisory, the severity and the open tracking issue #10969.

**Non-Goals:**
- No `pillow` bump or lock change.
- No code change to `devops scan report` or to the expiry parser.
- No change to `SECURITY.md` or to the other scanners.

## Decisions

- **Edit the existing comment date only.** Keep the two-line comment and the form `Expires 2026-12-28.` so `_UV_AUDIT_EXPIRES_RE` (`src/devops_cli/security/ignore_expiry.py:27-29`) reads the new date and `_extract_issue` still reads `#10969`. Keep the entry in the same `ignore-until-fixed` list of two comment lines followed by the quoted finding ID, the form that `_read_uv_audit_ignores` reads.
- **Keep the entry under `ignore-until-fixed`, not `ignore`.** `uv` stops applying an `ignore-until-fixed` entry when the advisory names a fixed version, so the entry cannot outlive the fix.
- **Use 2026-12-28.** This is 3 more days from the current expiry 2026-12-25, the date that #11235 expects and the renewal step of `SECURITY.md`. It stays within the 14-day limit that ends on 2027-01-05.

## Rejected alternatives

- **Bump `pillow`.** No released version holds the fix: `uv.lock:2726-2727` pins 13.0.0, and the comment of 2026-12-24 on the open issue #10969 records that 13.0.0 is the newest on PyPI and the advisory names no patched version.
- **Remove the entry.** `uv audit` would fail again with GHSA-rr9w-vmjp-9cg9 because no released version holds the fix; #11235 requires the entry to remain until a fixed release exists.
- **Move the entry to `ignore`.** `uv` would keep hiding the finding after the advisory names a fixed version, contrary to `SECURITY.md`, "The newest release holds the vulnerable version".
- **Add a test or change the parser.** The parser already reads the date from the comment (`src/devops_cli/security/ignore_expiry.py:215`). A test that reads this config value is forbidden by `openspec/config.yaml` (specs); the scan commands in `tasks.md` are the proof.

## Risks / Trade-offs

- The entry ends on 2026-12-28, so `devops scan report` exits 1 from 2026-12-27 (1 UTC day before the end) unless a fixed release is out or the entry is renewed. The follow-up task in `tasks.md` requires a new check on or before that day.
- `uv audit` does not enforce the date in the comment. Only `devops scan report` reads it; the check and the renewal follow-up enforce the date.
- After 2027-01-05 the owner must decide whether to renew past the agent limit or fix (`SECURITY.md`).

## Open Questions

None.
