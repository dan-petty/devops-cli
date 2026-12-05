# roadmap-inherit Specification

## Purpose

Routes blocker priority-inheritance comments from `src/devops_cli/roadmap/steps/inherit.py` through the central job comment writer (`RoadmapStore.job_comment`) using `CommentJob.INHERIT` and `CONST_ROADMAP_INHERIT_COMMENT_MARKER`.

## Requirements

### Requirement: Inherit step writes blocker comments through the central job comment writer
`run_inherit` SHALL emit blocker priority-raise comments via `store.job_comment` with `CommentJob.INHERIT` and `CONST_ROADMAP_INHERIT_COMMENT_MARKER` so no direct `store.comment()` call remains in `src/devops_cli/roadmap/steps/inherit.py`.

#### Scenario: Architecture invariant and inherit marker assertion
- **WHEN** `run_inherit` raises a blocker priority and writes a comment
- **THEN** the posted comment carries `CONST_ROADMAP_INHERIT_COMMENT_MARKER`, and `test_no_direct_comment_calls_outside_writer` passes with zero violations
