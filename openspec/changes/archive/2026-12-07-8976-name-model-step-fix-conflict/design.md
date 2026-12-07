# Design

## Decisions

- Export `is_rule_path(name)` from `src/devops_cli/roadmap/phases/rebase.py` and import it inside `fix_conflict.plan_reason` (matching `rebase.py`'s lazy import of `fix_conflict` to avoid a circular import). Delete `_settles`.
- When `tier1_mode == "on"` and `not release`, if all paths satisfy `is_rule_path`, report taking the default branch with tier 1; otherwise name tier 1 for generated docs, lockfile, and archive conflicts and the model conflict step for remaining paths.

## Rejected alternatives

- Adding a separate `tier2_mode` setting: rejected because `#8976` aligns texts and plan classification with existing behavior rather than introducing new behavior toggles.
