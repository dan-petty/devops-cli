# Proposal: devops repos onboard closes an empty template pull request (#7888)

## Why

`devops repos onboard` leaves an open draft `ci/repository-template` pull request open when it changes no file against the default branch. Row 9 repairs its branch to the default head tree and row 11 skips merging it, and every later run reports both rows as `present`, so the empty draft pull request stays open until a person closes it manually.

## What Changes

- Add a `template-pull-close` route (`PATCH /repos/{repo}/pulls/{pull}`, `RouteOwner.TEMPLATE_PULL`) to `src/devops_cli/github/onboard/routes.py`.
- In `src/devops_cli/github/onboard/template_pr.py`, detect when an open template pull request has the same tree as the default branch head (`_head_matches_default_tree` / `changes` empty and `not missing`, or after row 9 repairs it) and close it via `writer.rest("template-pull-close", ..., {"state": "closed"})`, returning `Row(9, ..., RowState.APPLIED, ...)` with a reason naming `#<number>` and `closed`.
- Update `docs/repos/onboard.md` (rows 9 and 11 and "Files that the repository owns") and the `repos-onboard` OpenSpec specification (`Row 11 merges no pull request that adds no file` plus the new close requirements).
- Add regression tests in `tests/github/onboard/test_onboard_rows.py` covering an already-empty open template pull request, a repaired open template pull request that becomes empty, keeping a non-empty pull request open, and a clean second run.

## Capabilities

### Modified Capabilities
- `repos-onboard`: row 9 closes an open template pull request whose head tree equals the default branch tree and names `#<number>` as closed in its row reason; `Row 11 merges no pull request that adds no file` records the rule.

## Impact

- Affected code: `src/devops_cli/github/onboard/routes.py`, `src/devops_cli/github/onboard/template_pr.py`.
- Affected tests: `tests/github/onboard/test_onboard_rows.py`, `tests/github/onboard/test_onboard_routes.py`.
- Affected docs: `docs/repos/onboard.md`, `openspec/specs/repos-onboard/spec.md`.
