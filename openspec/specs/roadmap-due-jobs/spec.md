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

### Requirement: Refine is due on a changed resolve answer
`due_jobs` SHALL name `Job.REFINE` for an open item that is no tracker, has the Status New or Ready and is in the phases New, Judged, Researched or Ready, when `resolve.answers_hash` differs from `refine.resolve_answers_hash`. It SHALL name no refine for an item that holds no `resolve.answers_hash`, for an equal pair of hashes for an item of another Status, and for an item that a skip condition holds. It SHALL write no due mark.

#### Scenario: A Ready item with a changed answer
- **WHEN** a Ready item holds `resolve.answers_hash` that differs from `refine.resolve_answers_hash`, and its body and alternatives marks are current
- **THEN** `due_jobs` returns `Job.REFINE`

#### Scenario: Equal hashes
- **WHEN** the item holds equal `resolve.answers_hash` and `refine.resolve_answers_hash`
- **THEN** `due_jobs` does not return `Job.REFINE`

#### Scenario: A person cause holds the item
- **WHEN** the item holds `refine.next_step` of `person` and a changed `resolve.answers_hash`
- **THEN** `due_jobs` returns an empty set

### Requirement: A Staged plan that names a workflow file takes the G1 path
`DueSubject` SHALL hold the fact `plan_names_workflow`. When it is true, `due_jobs` SHALL give a Staged item the G1 path whatever `effort_passes` says: it SHALL name no `implement` and SHALL keep the ready and fix steps of the watch. The fact SHALL be the result of `workflow_paths` over the `tasks.md` that the watch row reads.

#### Scenario: An effort item whose plan names a workflow file
- **WHEN** `due_jobs` evaluates a Staged item with `effort_passes=True`, `plan_names_workflow=True` and a green plan draft
- **THEN** the result holds `ready` and not `implement`

#### Scenario: An effort item whose plan names no workflow file
- **WHEN** `due_jobs` evaluates the same item with `plan_names_workflow=False`
- **THEN** the result holds `implement` and not `ready`

### Requirement: No alternatives check is due in the delay of a failed check
`due_jobs` SHALL leave out `Job.ALTERNATIVES` while the delay after a failed alternatives check holds the item, by the rule of the selection of the check. `devops roadmap explain <number>` SHALL then print the cause of the failure and the time of the next try, for an item that the selection can take.

#### Scenario: An item in the delay
- **WHEN** the check of an open New item failed 30 minutes ago with the class `provider`, and `explain_item` reads the item
- **THEN** `Explanation.due_jobs` does not hold `alternatives`, and the rendered output gives the class and the time 1 hour after the failure

#### Scenario: A claimed item
- **WHEN** the same item has the label `owner/agent`
- **THEN** the rendered output gives no time of a next try, because no round takes the item

#### Scenario: The delay ended
- **WHEN** `due_jobs` reads the item 1 hour after the failure
- **THEN** the result holds `Job.ALTERNATIVES`

### Requirement: One rule says that the alternatives check is due
`due_jobs` and the round of the alternatives check SHALL use one function to decide that the check of an item is due. The check is due when the item has none, when it is older than `roadmap.alternatives.recheck_days`, when the text of a person changed, or when the ADRs in force changed for an item of no skip class. `devops roadmap explain <number>` SHALL read the ADRs from its clone and SHALL send no request for them, and its dry run SHALL list that read.

#### Scenario: Both answers for one item
- **WHEN** a test gives an item with an old check, with other ADRs, with another text, with no check, or of a skip class with other ADRs to the round and to `due_jobs`
- **THEN** both take the item in the first four cases, and neither takes it in the last case

#### Scenario: The ADRs of the clone
- **WHEN** the check of a New item read the ADR of the default branch, and `explain_item` reads the item after a change of that ADR
- **THEN** `Explanation.due_jobs` holds `alternatives`, and the store gets no read of `docs/adr`
