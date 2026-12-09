# Proposal: due_jobs names refine on a changed resolve answer

## Why

Issue #8528. The selection of refine takes an item again when `resolve_answers_changed` is true (#8588). `due_jobs`, which the watch row and `devops roadmap explain` call, does not use that rule: `_new_or_judged_jobs` names refine for a judged item only when its body changed or the alternatives check recorded a verdict, and `_ready_jobs` never names it. So `explain` shows no refine for an item whose resolver answers changed, and the two callers disagree. ADR 0049 makes `due_jobs` the one place of the due decision.

## What Changes

- `due_jobs` names `refine` for an open item that is no tracker, with the Status New or Ready, in the phases New, Judged, Researched and Ready, when `resolve_answers_changed(item)` is true. The rule compares `resolve.answers_hash` with `refine.resolve_answers_hash`, the mark of the last refine round.
- The existing skip conditions stay first. An item that waits on a person (`refine.next_step` of `person`, `split` or `failed`), that a person holds, that is claimed or that runs a unit gets no due job, also when its answers changed.
- `due_jobs` writes no due mark and adds no `refine.at` key.
- `docs/ROADMAP_WORKFLOW.md` names the rule in the row of refine.

## Capabilities

- Modified: `roadmap-due-jobs`.

## Impact

`devops roadmap explain` lists `refine` for an item whose answers changed. The sweep reads the same set. The change reads two record keys and sends no request.

## Feasibility

On main at 6841cb356, `resolve_answers_changed` is in `refine_resolve.py` and `due.py` does not call it. Importing it adds only the module `refine_resolve` to the modules that `due.py` loads, so `due.py` stays free of new network and model code.

## Existing Tool Considered

No tool covers this. The rule is one branch of the pure `due_jobs` predicate, and it reuses `resolve_answers_changed` of #8588, so the selection and `due_jobs` have one implementation.
