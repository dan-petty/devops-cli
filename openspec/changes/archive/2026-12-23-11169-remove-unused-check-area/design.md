# Design

## Decisions
- Choose option 2 of #11169 (record the gap in ADR 0071 `Status History` and remove the unused `check_area` parameter) because no area-check runner or verdict store exists in `src/`.
- Keep `max_area_checks`, `area_queue`, `area_checks`, and `area_checks_cut` intact so `ImproveReport` and `roadmap.brain.weekly_area_checks` stay compatible.

## Rejected alternatives
- **Build an area-check runner, verdict store, and digest section.** Rejected because no owner request or prerequisite store exists; mirrors #7389 / PR #11161.
