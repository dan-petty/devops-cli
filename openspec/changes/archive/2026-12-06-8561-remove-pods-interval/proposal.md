# Proposal: #8561

## Why
`devops k8s pods` declares `--interval` (`HELP.k8s.interval`) with default `3.0`, even though the command never reads `interval` (`--watch` streams pod events directly and non-watch runs once).

## What Changes
- Remove `interval` parameter from `pods_cmd` in `src/devops_cli/commands/k8s/diagnostics.py`.
- Remove `HELP.k8s.interval` from `src/devops_cli/lang/en/help.py` and `"interval"` from `_PATH_PARAM_RESTRICTIONS[("k8s", "pods")]` in `src/devops_cli/ai/mcp/generator.py`.
- Regenerate `docs/commands/k8s.md` and add `test_k8s_pods_rejects_removed_interval_option`.

## Capabilities
No spec-level capability changes (`skip_specs: true`); removes an unused CLI option.

## Impact
`devops k8s pods --interval 5` now exits with status code 2 (usage error).

## Feasibility
Confirmed against `src/devops_cli/commands/k8s/diagnostics.py:110-134` (`interval` unused) and `tests/commands/k8s/test_k8s.py`.

## Existing Tool Considered
Deletes dead option code (`alternatives` check verdict: `none`), adding zero dependencies and zero build cost.
