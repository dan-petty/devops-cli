# Proposal: #10970

## Why
`uv audit` (uv 0.13.15) has no expiry-date field for `[tool.uv.audit]` ignore entries, so expiry dates live only in comments in `pyproject.toml` and `devops scan report` could miss expiring or expired entries past the 3-day or 14-day limit.

## What Changes
- Parse `[tool.uv.audit]` `ignore` and `ignore-until-fixed` array entries in `pyproject.toml` inside `src/devops_cli/security/ignore_expiry.py`, extracting `Expires YYYY-MM-DD` (or `Expires: YYYY-MM-DD`) and `#<issue>` from preceding or inline comments.
- Include expiring `[tool.uv.audit]` entries in `collect_expiring_ignores` / `devops scan report` with source `pyproject.toml:tool.uv.audit`.
- Update `SECURITY.md` Renewal documentation to state that `devops scan report` checks `[tool.uv.audit]` comments.
- Add unit test coverage in `tests/security/test_ignore_expiry.py`.

## Capabilities
- `security-controls`: expiry detection for `[tool.uv.audit]` ignore entries.

## Impact
- Prevents `uv audit` ignore entries from silently staying past their expiry date.

## Feasibility
Confirmed against `pyproject.toml:409-418` (`GHSA-rr9w-vmjp-9cg9` with `# ... (#10969). Expires 2026-12-25.`) and `src/devops_cli/security/ignore_expiry.py`.

## Existing Tool Considered
`uv audit` has no built-in expiry field as of uv 0.13.15; extending the existing `ignore_expiry.py` detector reuses `devops scan report` (~60 lines, < 5 minutes).
