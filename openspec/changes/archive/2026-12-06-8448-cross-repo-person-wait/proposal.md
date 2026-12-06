# Proposal: #8448

## Why

Refine drops qualified `owner/name#<n>` references to repositories outside the item's own repository in `_text_issues`, `_wait_refs`, and `_named_cause_ended`. An item waiting on an issue in another repository that `service.repos` already manages (such as `dan-petty/homelab`) therefore stays at `next_step=person` after that issue closes.

## What Changes

- Retain qualified `owner/name#<n>` wait references for repositories listed in `service.repos` (recording them as `owner/name#<n>` in `refine.wait_refs`) while keeping the shared `CONST_ROADMAP_REFINE_MAX_WAIT_CHECKS` (5) limit across own and cross-repository issues.
- Preserve `#7379`: bare `#<n>` numbers matching cross-repository links end no wait, and references to repositories outside `service.repos` end no wait and trigger no store calls.
- Open cross-repository stores via `get_roadmap_store` in `_named_cause_ended` when checking closures after wait start.
- Update `docs/roadmap/refine.md` and `openspec/specs/roadmap-refine/waits/spec.md` to state the `service.repos` wait rule and note that `Dependencies` stays own-repository only.

## Capabilities

### Modified Capabilities

- `roadmap-refine/waits`: Record and check qualified `owner/name#<n>` wait references for repositories in `service.repos` under the shared limit of 5 issues, while keeping cross-repo links and non-`service.repos` references ignored and keeping `Dependencies` own-repository only.

## Impact

- Code: `src/devops_cli/roadmap/refine/refine.py` (`_text_issues`, `_wait_refs`, `_ref_paths`, `_named_cause_ended`, `_Selection`, `_wait_state`, `_wait_still_on`, `_recorded_reads`).
- Docs: `docs/roadmap/refine.md`.
- Tests: `tests/roadmap/refine/test_roadmap_refine_person_wait.py`.

## Feasibility

Confirmed in `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/stores/store.py`, `docs/roadmap/refine.md`, and `openspec/specs/roadmap-refine/waits/spec.md`.

## Existing Tool Considered

The alternatives check recorded `none` (Tool: none found). GitHub clients read issues but do not decide refine person-wait wakeups or maintain `refine.wait_refs`. Build cost: ~8,000 tokens and ~3 hours.
