# Proposal: #7445

## Why
Row 10 of `devops repos onboard` emits `ruleset <name>: required checks <list>` whenever a ruleset differs from live settings, even when required checks already match and another key or rule type differs (such as `code_scanning` or `code_quality`). This hides which ruleset fields row 10 will update in `--plan` and apply output.

## What Changes
- Compare `desired` and `live` rulesets by rule type and top-level keys in `src/devops_cli/github/onboard/settings_rows.py`.
- Emit `change_lines` entries for non-rule keys and added, modified, or removed rules, naming each differing rule type.
- Emit `required checks ...` only when required check names differ or checks are dropped, and keep plan and applied change lines identical.

## Capabilities
- `repos-onboard`: Report each differing ruleset key and rule type in row 10 while reporting required checks only when they differ.

## Impact
- `src/devops_cli/github/onboard/settings_rows.py`: Adds `_ruleset_change_lines` and rule-level diff helpers.
- `tests/github/onboard/test_onboard_rows.py`: Adds regression tests covering added rules, omitted matching checks, non-rule key diffs, and applied output.

## Feasibility
Confirmed in `src/devops_cli/github/onboard/settings_rows.py:830` and `src/devops_cli/github/onboard/model.py:206`.

## Existing Tool Considered
Alternatives check verdict `none`; reused `change_lines` and `differences` from `devops_cli.github.onboard.model`.
