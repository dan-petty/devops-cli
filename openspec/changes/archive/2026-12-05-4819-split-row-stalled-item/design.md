# Design

## Decisions
- **New `src/devops_cli/roadmap/split/split.py` + `src/devops_cli/ai/tasks/roadmap_split.md`**: Commit `e6e4decca (#8332)` deleted `stage_split.py`, so the split planner, deterministic validator, classifier, and intake-based sub-issue filer live in a clean subpackage following `docs/roadmap/package-layout.md`.
- **Two-phase stall classification**: Strip non-size causes (`ci_infra`, `provider`, `refused_tool`, `conflict`, `open_dependency`, `person_wait`) before recognizing size causes (`needs-split`, `stage.needs_split`, `refine.needs_split`, `too-large` stage return, repeated `plan_defect`/`parser` on same text hash, refused plan, implement stops `limit_reached`/`timeout`/`plan_defect`/`no_change_in_fix`/no repair rounds left, or size `FailureLedger` suspend), and skip as `under_cap` when each task group has `<= 5` `changes` paths.
- **Intake sub-issue filing & checkpointed `SplitRecordKey`**: Route every split part through `intake` (`NewCandidate(source=f"#{parent.number}")`) + `store.add_sub_issue`, persisting `split.input_hash`, `split.parts`, and `split.filed_at` after each part so interrupted runs resume cleanly on remaining parts only. Milestone parents receive a reason comment and zero split parts.
- **`DEFAULT_DUE_TABLE` row with `ServiceRow.SPLIT`**: Register `split` in `MODEL_LANE_ROWS` (`DEFAULT_DUE_TABLE`) with its per-item due predicate (`is_split_due`) returning true when an eligible `needs-split` item has no running unit.
- **Docs updates**: Replace `#4817` with `#4819` on the `split` row and remove the `#4812` `group` row from `docs/roadmap/jobs.md`.

## Rejected alternatives
- Splitting in `refine` or `stage`: mixes item-level split filing with refinement/planning pods.
- Splitting every `needs-split` or stopped item without filtering non-size causes or small plans: wastes tokens on `ci_infra` outages and small plans already under the 5-path cap.
- Creating sub-issues via bare `add_sub_issue` outside `intake`: bypasses duplicate checks, placement, and sub-issue invariants.
