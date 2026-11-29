# Proposal: #7503

## Why
`devops tf` maintains its own OpenTofu plan text counter (`devops tf notify-plan`), its own `python-hcl2` configuration parser, and a declared-versus-state comparison in `src/devops_cli/tf/analysis.py`. That custom plan parser breaks when plan wording changes (#4929), prints without posting (#3644), and duplicates OpenTofu's own dependency graph and drift reporting (#5319).

## What Changes
- **REMOVE** `devops tf notify-plan`, its `_PLAN_ACTION_COUNT` regex, its `tf_notify_plan` MCP exposure, and its tests and generated doc entries (replaced by `tfcmt`, whose devtools image install is tracked in #7576).
- **REMOVE** the HCL configuration parser (`parse_hcl_directory`, `extract_references`, `hcl2.load`, `IaCConfiguration`, `IaCResource`, `IaCModule`, and `analyze_directory`) and the declared-versus-state comparison (`missing_from_state`, `orphaned_in_state`) from `src/devops_cli/tf/analysis.py` and `src/devops_cli/models/tf.py`.
- **CHANGE** `devops tf graph` to read its dependency graph from `tofu graph` DOT output via `parse_dot_graph` / `read_dot_graph`.
- **CHANGE** blast-radius analysis to read resources and their expression/`depends_on` references from the `configuration` section of `tofu show -json` plan output (`parse_plan_graph` / `blast_radius_from_plan` / `read_plan_graph`) without opening HCL files.
- **CHANGE** `detect_drift` to report live drift solely from `resource_drift` (and `values`/`checks`) of `tofu show -json` output.

## Capabilities

### New Capabilities
- `tf-graph-plan-json`: Reading the resource dependency graph from `tofu graph` DOT output and computing blast radius from `tofu show -json` `configuration` without HCL parsing.

### Modified Capabilities
- `tf-drift`: Drop declared-versus-state HCL comparison and report `resource_drift` from `tofu show -json`.
- `tf-notify-plan`: Remove the `devops tf notify-plan` command and `tf_notify_plan` MCP tool.
- `command-dry-run-class`: Update `tf-no-external-request` command inventory to omit `tf notify-plan`.
- `cli-format-choices`: Update `--format` command coverage after removing `tf notify-plan`.

## Impact
- `src/devops_cli/commands/tf.py`, `src/devops_cli/tf/analysis.py`, `src/devops_cli/models/tf.py`, `src/devops_cli/ai/mcp/path_confinement.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/{help,messages}.py`
- `tests/tf/test_tf_analysis.py`, `tests/commands/test_tf*.py`, `tests/commands/test_format_choices.py`, `tests/commands/test_cli_format_adoption.py`, `tests/ai/mcp/`, `tests/module_durations.json`
- Generated docs (`CLI_REFERENCE.md`, `MCP_TOOLS.md`, `docs/commands/tf.md`)

## Feasibility
Confirmed against `tofu` (`/usr/local/bin/tofu`): `tofu graph` emits DOT edges between `[root] <address> (expand)` nodes and `tofu show -json <planfile>` emits `configuration.root_module` (with nested `module_calls.<name>.module`) containing resource `address`, `expressions.*.references`, and `depends_on`. Installing `tfcmt` in `ghcr.io/dan-petty/devtools` is deferred to #7576 because the image is pinned by digest in `.devcontainer/Dockerfile:10`.

## Existing Tool Considered
`tfcmt` (MIT, https://github.com/suzuki-shunsuke/tfcmt, fetched 2026-11-28) covers PR plan comments and change counts. OpenTofu (`tofu graph`, `tofu show -json`, `tofu plan -refresh-only -detailed-exitcode`) covers the dependency graph, resource references, and drift detection. No open tool computes transitive blast radius from plan JSON, so `compute_blast_radius` and the thin `tofu graph` DOT / `tofu show -json` `configuration` readers remain (~2,000 tokens and ~2 hours for the JSON reader; ~500 tokens and <1 hour for the DOT reader).
