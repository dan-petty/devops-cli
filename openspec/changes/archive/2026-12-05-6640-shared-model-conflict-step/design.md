## Architecture
- `src/devops_cli/roadmap/phases/rebase.py` defines:
  - `ConflictSide` (`path`, `base`, `ours`, `theirs`) read from git index stages `:1:`, `:2:`, and `:3:`.
  - `ConflictResolution` and `ResolvedConflictFile` (structured output from `pydantic_ai.Agent` using `roadmap_resolve_conflict.md`).
  - `read_plan_scope(path, issue)` reading the change folder (`openspec/changes/<issue>-*` or `openspec/changes/archive/*-<issue>-*`) `proposal.md` and `tasks.md`.
  - `settle_stop` runs deterministic rules first for generated docs and `uv.lock` (even on mixed commits) and calls the conflict resolver only for remaining paths (excluding release paths and path-traversal/symlink targets, and stripping `GH_TOKEN` / `GITHUB_TOKEN` / `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` around the model call).
- `fix_conflict_phases.py`, `implement_phases.py`, and `fix_checks_phases.py` pass a model / resolver into `rebase_onto` / `rebase_or_abort` and record `FailureClass.CONFLICT` on unsettled conflict stops, pushing nothing.

## Rejected alternatives
- **Add a separate conflict module under `roadmap/steps/`**: Rejected because `src/devops_cli/roadmap/phases/rebase.py` already owns `settle_stop`, `rebase_onto`, and `rebase_or_abort` shared by `implement_phases.py`, `fix_checks_phases.py`, and `fix_conflict_phases.py`.
- **Pass only unified diffs to the model**: Rejected because continuing a rebase requires writing complete file contents to the working tree before `git add` and `git rebase --continue`.
- **Route generated docs and `uv.lock` to the model**: Rejected because `settle_stop` in `rebase.py` already settles generated docs and `uv.lock` deterministically and #6640 requires rules to run before the model.
