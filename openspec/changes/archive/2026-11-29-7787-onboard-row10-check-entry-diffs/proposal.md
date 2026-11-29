# Proposal: #7787

## Why

In `src/devops_cli/github/onboard/settings_rows.py`, `_required_check_lines` only compares the set of check `context` names (`set(d_checks) != set(l_checks)`) plus non-check parameters (`_rule_without_checks`). When `required_status_checks` entries differ only on fields such as `integration_id` or when the live ruleset holds duplicate check entries, `_rule_change_lines` returns `[]` and `_ruleset_change_lines` falls back to `change_lines(diff)`, dumping the full raw `rules` list. Closes #7787.

## What Changes

- Extract `_rule_check_entries` and `_entry_diff_lines` in `src/devops_cli/github/onboard/settings_rows.py` so `_required_check_lines` detects entry-level differences (such as differing `integration_id` values or duplicate live entries) and emits concise change lines instead of falling back to dumping the full `rules` list.
- Add tests in `tests/github/onboard/test_onboard_rows.py` for differing `integration_id` values and duplicate live entries in `required_status_checks`.
- Update `openspec/specs/repos-onboard/spec.md` for Row 10 ruleset entry diff reporting.

## Capabilities

- `repos-onboard` (modified): Row 10 reports concise change lines for entry-level `required_status_checks` differences (fields such as `integration_id` and duplicate live entries).

## Impact

- `devops repos onboard --plan` and `--confirm` show concise rule entry diff lines rather than raw `rules: [...]` dumps on repositories with differing `integration_id` or duplicate check entries.
- Rollback: `git revert`.

## Feasibility

- Verified in `src/devops_cli/github/onboard/settings_rows.py:811-907` and `src/devops_cli/github/onboard/model.py:167-227`.

## Existing Tool Considered

Uses the repository's existing `differences` and `change_lines` helpers in `src/devops_cli/github/onboard/model.py`. No external tool applies to onboard row 10 formatting. Estimated cost: ~3k tokens, ~15 minutes.
