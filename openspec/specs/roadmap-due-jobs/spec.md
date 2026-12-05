# roadmap-due-jobs Specification

## Purpose

Provide pure deterministic predicates (`due_jobs`) for roadmap jobs, integrate them into `explain`, and document the pipeline job table in `docs/ROADMAP_WORKFLOW.md` (ADR 0049, #5504).

## Requirements

### Requirement: Pure due_jobs function
The roadmap code SHALL provide a pure function `due_jobs(subject)` in `src/devops_cli/roadmap/due.py` that returns a `frozenset[Job]` of due jobs over the item labels, job record, pull request facts, and running units.

#### Scenario: Due job for a built job state
- **WHEN** `due_jobs` evaluates a `DueSubject` representing a built pipeline state
- **THEN** it returns a `frozenset` holding the due job(s) for that state

### Requirement: Skip conditions
`due_jobs` MUST return an empty `frozenset` for any item carrying `owner/agent`, `owner/human`, `needs-split`, a person cause, or an active running unit.

#### Scenario: Skip condition gives no due job
- **WHEN** an item has `owner/agent`, `owner/human`, `needs-split`, a recorded person cause, or its number in `running_units`
- **THEN** `due_jobs` returns `frozenset()`

### Requirement: Outside hash for research and premise keys
Research (`alternatives`) and refine-outside checks SHALL use the outside body hash so that changing only the refine marker section makes neither research nor premise due again.

#### Scenario: Refine write leaves research and refine non-due
- **WHEN** only the refine block of an item body changes while `alternatives.body_hash` and `refine.body_hash` match the outside hash and `refine.next_step` is `ready`
- **THEN** `due_jobs` returns neither `Job.ALTERNATIVES` nor `Job.REFINE`

### Requirement: One Staged path
For an item in `Phase.STAGED`, `due_jobs` SHALL emit at most one Staged path (`effort_passes=True` continuation or `effort_passes=False` G1 wait) and MUST NOT emit both `Job.IMPLEMENT` and `Job.STAGE`/`Job.READY` together.

#### Scenario: Staged item yields one path
- **WHEN** `due_jobs` evaluates a `Phase.STAGED` item with `effort_passes=True` or `effort_passes=False`
- **THEN** at most one Staged path appears in the returned `frozenset`

### Requirement: Explain surfaces phase and due jobs
`devops roadmap explain <number>` SHALL include `due_jobs` on `Explanation` and render them alongside the phase.

#### Scenario: Explain renders phase and due jobs
- **WHEN** `explain_item` and `render_explanation` run on an open item
- **THEN** `Explanation.due_jobs` holds the sorted due job names and the rendered output displays them
