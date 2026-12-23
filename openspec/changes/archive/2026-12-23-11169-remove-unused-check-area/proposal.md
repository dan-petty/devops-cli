# Proposal: #11169

## Why
ADR 0071 (item 2) says that the verdict of an area check goes to the brain digest of each member, but no area-check runner or verdict store exists. `run_improve` in `src/devops_cli/roadmap/brain_weekly.py` accepted a `check_area` callback that no production code passed.

## What Changes
- Record in `## Status History` of `docs/adr/0071-the-check-reads-a-brain-digest-through-two-cache-tiers.md` that item 2 (area verdict in the brain digest) is not built.
- Remove the unused `check_area` parameter and its dead branch from `run_improve` in `src/devops_cli/roadmap/brain_weekly.py`.
- Update `tests/roadmap/test_brain_weekly.py` to remove the `check_area` callback and assert `area_checks == 1` and `area_checks_cut == 1`.

## Capabilities
- `project-brain/digest`: already states that the digest holds no area verdict while the brain index holds no area check.

## Impact
No behavior change for live runs; removes dead code and keeps ADR 0071 accurate, matching the precedent of #7389 / PR #11161.

## Feasibility
Confirmed by grepping `src/`, `docs/`, and `openspec/specs/`: zero callers in `src/` pass `check_area`, ADR 0023 already records the missing area check, and `openspec/specs/project-brain/digest/spec.md` already specifies that the digest holds no area verdict.

## Existing Tool Considered
No external tool applies: this change updates ADR 0071 and removes an unused parameter.
