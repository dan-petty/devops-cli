# Proposal: #4943

## Why
Eight commands list `csv` in their `--format` help (`Output format (table, json, yaml, csv)`) and fail with `Unknown output format` when passed `--format csv`. The remaining CLI `--format` options also declare plain `str` instead of an enum type, so help text and runtime validation drift across commands. Closes #4943.

## What Changes
- Define `SerializationFormat(StrEnum)` (`json`, `table`, `yaml`, `yml`) and shared CLI format enums (`TableJsonFormat`, `TableJsonYamlFormat`, etc.) in `src/devops_cli/output/serialization.py`.
- Replace every `--format` option's plain `str` annotation across `src/devops_cli/commands/` with the `StrEnum` of values accepted by that command and `case_sensitive=False`.
- Replace `"Output format (table, json, yaml, csv)"` in `src/devops_cli/commands/tf.py` and `src/devops_cli/commands/status_cmd.py` and update `HELP.options.format_type` in `src/devops_cli/lang/en/help.py` so no help claims unsupported `csv` or `markdown`.
- Update invalid-format tests in `tests/commands/`, `tests/docs/`, `tests/k8s/`, and `tests/security/` for Click exit-2 usage errors, add invariant tests in `tests/commands/test_format_choices.py`, and regenerate CLI docs and MCP snapshots.

## Capabilities
- `cli-format-choices` (added): define serialization format enums and require every `--format` CLI option to use an enum choice type with case-insensitive matching.

## Impact
- `--format` help displays accepted choices (such as `[json|table|yaml|yml]`) and Click refuses invalid values with exit 2 and accepted values before command bodies run.
- `normalize_format` retains `yml` normalization and `ValidationError` behavior for programmatic callers.
- Rollback: `git revert`.

## Feasibility
- Confirmed all 145 `"--format"` declarations across `src/devops_cli/commands/` and verified Typer 0.28 `StrEnum` + `case_sensitive=False` accepts `--format JSON`, rejects invalid values with exit 2, and feeds `docs/generator.py` `_format_typer_param`.

## Existing Tool Considered
- Uses Typer 0.28.0 (`StrEnum` option annotations with `case_sensitive=False`) already installed in `pyproject.toml`, matching `IssueCloseReason` in `src/devops_cli/commands/gh.py`. No external package supplies the project's `yml` alias or command-specific subsets; cost to write the small `StrEnum` definitions and regenerate docs is minor (~15k tokens).
