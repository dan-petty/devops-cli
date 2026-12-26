# roadmap-triage-premise Specification Delta

## RENAMED Requirements

- FROM: `### Requirement: Rule priority, shadow Jev, repair, and stage guard`
- TO: `### Requirement: Rule priority, shadow Jev, and stage guard`

## MODIFIED Requirements

### Requirement: Triage premise due rule and cap
The triage premise step SHALL select open non-tracker items holding `status/new`, a `priority/*` label, no claim or person cause, and no recorded `premise.verdict` for the current outside hash (`body_hashes`), and SHALL evaluate at most 5 items per pass without invoking `git clone`. It SHALL read each selected item from GitHub again before its verdict, and SHALL skip an item that is no longer due.

#### Scenario: Capped pass leaves remaining items due and preserves verdicts across refine writes
- **WHEN** `run_premise` evaluates 8 due items and then a refine block is appended inside `<!-- devops-roadmap-refine:start -->`
- **THEN** 5 items receive `premise.verdict`, `premise.rule`, `premise.at`, and `premise.body_hash`, 3 items stay due, zero subprocess clones run, and the refine write keeps the outside hash unchanged so judged items remain not due

#### Scenario: An item changes after the listing
- **WHEN** a person edits the text of a due item, or closes it, after the store read its listing and before `run_premise` judges the item
- **THEN** the verdict judges the new text of the person, and the closed item gets no verdict and no write

### Requirement: Rule priority, shadow Jev, and stage guard
`premise.verdict` SHALL return the band of a proven deterministic rule before any Jev shadow answer, SHALL record `premise_reject` for a `reject` in `mode="on"`, SHALL keep `premise_reject` unset in `mode="plan"`, SHALL never close an issue, and stage start SHALL read `premise.verdict` as a guard without making a premise model call.

#### Scenario: Proven rule overrides Jev shadow
- **WHEN** `evaluate_premise_decision` runs with a matching reject rule and Jev returning `continue`, and `run_premise` judges an item with an empty text in each mode, followed by `guard_recorded_premise` at stage start
- **THEN** `evaluate_premise_decision` returns `Band.REVIEW` (`Resolver.RULE`) with `shadow_band=Band.CONTINUE`, `on` records `premise_reject`, no close call occurs, `plan` writes recommendations only, and `guard_recorded_premise` rejects on recorded `reject` without model calls

## ADDED Requirements

### Requirement: Of the dependencies only an unplanned one refuses an item
The triage premise step SHALL read the dependencies with `body_dependencies`, as refine, the stage job and the implement job do. Of the dependencies, only one that is closed as not planned SHALL refuse an item. A dependency that is closed as completed and the own number of the item SHALL refuse nothing, because `open_dependency` ignores them. The step SHALL NOT change the text of an item.

#### Scenario: A completed dependency
- **WHEN** `run_premise` judges an item whose section names an issue closed as completed, and a job block below the section names the same issue
- **THEN** the verdict is `pass`, and the text and the job block stay as they are

#### Scenario: A dependency closed as not planned
- **WHEN** the section names an issue closed as completed and then an issue closed as not planned
- **THEN** the verdict is `reject` with the rule `closed_dependency_not_planned`
