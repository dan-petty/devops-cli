# Design

## Decisions
- Partition `held_differences(desired, live)` into non-`rules` top-level keys (formatted with `change_lines`) and per-rule differences keyed by `rule["type"]`.
- For `required_status_checks`, emit `ruleset <name>: required checks ...` only when check context sets differ or `dropped` checks exist (or on ruleset creation), and emit `change_lines` for non-check rule parameters when they differ.
- For all other rule types (`code_scanning`, `code_quality`, `deletion`, etc.), format added or changed rules with `change_lines` prefixed by `rules.<type>.` so every differing rule type appears in both `--plan` and `--confirm` outputs.

## Rejected alternatives
- Printing full live vs desired JSON dumps would obscure small diffs in verbose output.
- Building a standalone diff formatter would duplicate `devops_cli.github.onboard.model.change_lines`.
