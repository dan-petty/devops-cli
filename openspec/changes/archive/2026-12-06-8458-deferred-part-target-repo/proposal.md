# Proposal: #8458

## Why
Refine files every deferred part in the item's own repository (#8458). A deferred part that changes another repository cannot be delivered there, and the item record cannot read back a cross-repository issue number.

## What Changes
- Add optional `repository` (`<owner>/<name>`) to `DeferredPart` and document it in `src/devops_cli/ai/tasks/roadmap_refine_reply.md`.
- Check `service.repos` when a deferred part targets another repository; refuse with `refine_deferred_refused` when absent.
- Plan and file each cross-repository deferred part through `get_roadmap_store(target_repo)` with `Split from <owner>/<name>#<n>.`.
- Record cross-repository references as `<owner>/<name>#<n>` in `refine.deferred` and `Moved to new items`, and read them back in `_recorded_deferrals` and `deferred_issues`.
- Update `docs/roadmap/refine.md` and `roadmap-refine/deferred-parts`.

Fits in one pull request.

## Capabilities

### Modified Capabilities
- `roadmap-refine/deferred-parts`: file and track deferred parts in an optional configured target repository.

## Impact
- Affected code: `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/ai/tasks/roadmap_refine_reply.md`.
- Affected docs/tests: `docs/roadmap/refine.md`, `tests/roadmap/refine/test_roadmap_refine_deferred.py`.

## Feasibility
Confirmed in `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/stores/store.py`, and `src/devops_cli/config/settings.py`.

## Existing Tool Considered
`gh issue transfer` moves an issue to another repository of the same owner, but leaves the item record holding an old-repository number and creates issue noise in the wrong repository. No open tool covers cross-repository deferred-part filing in `devops roadmap refine`; `plan_intake` and `apply_intake` already take a `repo` argument and `get_roadmap_store` opens target stores with zero new dependencies. This change deletes no internal code (it replaces bare-integer `_recorded_numbers` parsing with `_parse_deferred_ref` and `_recorded_deferral_refs`).
