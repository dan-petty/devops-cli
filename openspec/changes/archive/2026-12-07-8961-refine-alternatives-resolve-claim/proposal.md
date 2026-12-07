# Proposal: #8961

## Why

The Service claim contract states that the Service takes no item claimed by an agent or a person (`owner/agent` or `owner/human`). The `refine`, `alternatives`, and `resolve` rows lacked this check in item selection (`resolve` skipped only `owner/agent`), so rounds modified items claimed by people.

## What Changes

- Use `claimed_by()` in `refine` (`_Selection.consider` and `_select_single_candidate`) so items claimed by `owner/agent` or `owner/human` wait with `NextStep.NONE` and `item_left_claimed`, while `owner/service` remains selectable.
- Add `claimed_by(item) is None` to `alternatives._is_eligible`.
- Replace the `owner/agent`-only check in `resolve._is_eligible_item` with `claimed_by(item) is not None`.
- Update `claim` CLI help, regenerated command docs, and `docs/roadmap/refine.md`.

## Capabilities

### Modified Capabilities
- `roadmap-refine/selection`: Refine rounds and `--item` leave out items claimed by `owner/human` or `owner/agent`.
- `roadmap-alternatives/selection`: Alternatives rounds leave out items claimed by `owner/human` or `owner/agent`.
- `roadmap-resolve`: Resolve rounds skip items claimed by `owner/human` or `owner/agent` via `claimed_by`.

## Impact

- `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/alternatives.py`, `src/devops_cli/roadmap/resolve.py`
- `src/devops_cli/lang/en/help.py`, `docs/commands/roadmap.md`, `docs/CLI_REFERENCE.md`, `docs/roadmap/refine.md`

## Feasibility

Verified directly in `claim.py:6,93-98`, `refine.py:3082,4155`, `alternatives.py:872`, `resolve.py:392`, and `help.py:2105-2110`.

## Existing Tool Considered

No external open tool selects internal roadmap Service rows. The change reuses the existing `claimed_by()` predicate and `item_left_claimed` message rather than adding a new claim rule.
