# Design

## Decisions

- Reuse `_rule_check_entries(rule)` for both `_check_contexts` and `_entry_diff_lines` to avoid duplicating `required_status_checks` parameter traversal.
- When `set(d_checks) == set(l_checks)` and `not dropped`, call `_entry_diff_lines` using `differences(list(d_entries), list(l_entries))`. For each differing field on a matching context, format via `change_lines(..., prefix=f"rules.required_status_checks.parameters.required_status_checks[{ctx}].")`; for duplicate live entries, emit `remove duplicate entries (<contexts>)`.

## Rejected alternatives

- Re-emitting `ruleset <name>: required checks <contexts>` when entry sub-fields differ: violates the requirement to emit `required checks` only when check contexts differ or drop, and hides which entry field (`integration_id`) changed.
