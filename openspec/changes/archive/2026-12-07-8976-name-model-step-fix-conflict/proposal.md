# Proposal: #8976

## Why

The shared model conflict step (`#6640`, PR `#8674`) sends non-rule conflicts to the model resolver during a confirmed `fix-conflict` round, and `settle_stop` (`rebase.py`) treats OpenSpec archive paths as rule paths alongside generated docs and `uv.lock`. However, `fix_conflict.plan_reason` still used a separate `_settles` helper (excluding archive paths) and logged `Plan: stop, because tier 1 settles only generated document and lockfile conflicts`, and docstrings, CLI help, `tier1_mode` setting description, and specs still omitted the model step.

## What Changes

- Make `is_rule_path` public in `src/devops_cli/roadmap/phases/rebase.py` and call it from `fix_conflict.plan_reason`, deleting `_settles`.
- Update `plan_reason` for `tier1_mode == "on"` with non-rule paths to describe tier 1 rules plus the model conflict step instead of stopping unconditionally.
- Update module/phase docstrings, CLI help (`step_fix_conflict`, `step_fix_conflict_phase`), `roadmap.fix_conflict.tier1_mode` description, regenerated docs, and `openspec/specs/roadmap-fix-conflict/spec.md`.

## Capabilities

### Modified Capabilities
- `roadmap-fix-conflict`: Align `plan_reason` with `is_rule_path` (including OpenSpec archive paths) and name the model conflict step for remaining conflicted paths.

## Impact

- `src/devops_cli/roadmap/phases/rebase.py`, `src/devops_cli/roadmap/steps/fix_conflict.py`, `src/devops_cli/roadmap/steps/fix_conflict_phases.py`
- `src/devops_cli/lang/en/help.py`, `src/devops_cli/config/settings.py`
- `docs/CLI_REFERENCE.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/commands/roadmap.md`

## Feasibility

Verified directly against `src/devops_cli/roadmap/phases/rebase.py:305-375`, `src/devops_cli/roadmap/steps/fix_conflict.py:1-14,262-280`, and `src/devops_cli/roadmap/steps/fix_conflict_phases.py:15-20,311-334`.

## Existing Tool Considered

No outside tool applies. The change reuses `is_rule_path` already in `roadmap/phases/rebase.py` and updates text and spec descriptions.
