# roadmap-triage-premise Specification

## Purpose

The triage premise step evaluates open `status/new` items holding a `priority/*` label before refinement runs, using deterministic rules on the text and the dependencies and shadow Jev decisions via the GitHub API without cloning.

## Requirements

### Requirement: Triage premise due rule and cap
The triage premise step SHALL select open non-tracker items holding `status/new`, a `priority/*` label, no claim or person cause, and no recorded `premise.verdict` for the current outside hash (`body_hashes`), and SHALL evaluate at most 5 items per pass without invoking `git clone`. It SHALL read each selected item from GitHub again before its verdict, and SHALL skip an item that is no longer due.

#### Scenario: Capped pass leaves remaining items due and preserves verdicts across refine writes
- **WHEN** `run_premise` evaluates 8 due items and then a refine block is appended inside `<!-- devops-roadmap-refine:start -->`
- **THEN** 5 items receive `premise.verdict`, `premise.rule`, `premise.at`, and `premise.body_hash`, 3 items stay due, zero subprocess clones run, and the refine write keeps the outside hash unchanged so judged items remain not due

#### Scenario: An item changes after the listing
- **WHEN** a person edits the text of a due item, or closes it, after the store read its listing and before `run_premise` judges the item
- **THEN** a repair keeps the new text of the person, and the closed item gets no verdict and no write

### Requirement: Rule priority, shadow Jev, repair, and stage guard
`premise.verdict` SHALL return the band of a proven deterministic rule before any Jev shadow answer, SHALL attempt one mechanical repair before recording `premise_reject` in `mode="on"`, SHALL keep `premise_reject` unset in `mode="plan"`, SHALL never close an issue, and stage start SHALL read `premise.verdict` as a guard without making a premise model call.

#### Scenario: Proven rule overrides Jev shadow and fixable reject clears without cause
- **WHEN** `evaluate_premise_decision` runs with a matching reject rule and Jev returning `continue`, and `run_premise` processes fixable and unfixable items followed by `guard_recorded_premise` at stage start
- **THEN** `evaluate_premise_decision` returns `Band.REVIEW` (`Resolver.RULE`) with `shadow_band=Band.CONTINUE`, a fixable self-dependency clears in one repair with no `premise_reject`, no close call occurs, `plan` writes recommendations only, and `guard_recorded_premise` rejects on recorded `reject` without model calls

### Requirement: The triage judges no claim about the code
The triage premise step SHALL judge only the text outside the job blocks, the dependencies of the item and the state of each one, and SHALL read no file of the repository. The stage job SHALL return an item with a false claim about a class field to New also when the record holds `premise.verdict` `pass`.

#### Scenario: An absence phrase beside a method that exists
- **WHEN** a line of an item says that `RoundPause.before_round` has no caller, and the class defines that method
- **THEN** `resolve_premise_rule` returns `pass` with the rule `none`

#### Scenario: A false absence in an item that the triage passed
- **WHEN** the record holds `premise.verdict` `pass`, the body says that `PullStatus.labels` is absent, and the staging commit defines the field
- **THEN** the stage job returns the item to New, and its comment quotes the line of the probe

### Requirement: One repair removes each completed dependency
When no dependency of the item is closed as not planned, the one repair SHALL remove the number of each dependency that is closed as completed from the section `### Dependencies`, and SHALL keep the number of each open one.

#### Scenario: Two completed dependencies and an open one
- **WHEN** `run_premise` judges an item whose section names two issues closed as completed and one open issue
- **THEN** the verdict is `pass` after one repair, and the section names only the open issue

#### Scenario: A dependency closed as not planned
- **WHEN** the section names an issue closed as completed and then an issue closed as not planned
- **THEN** the verdict is `reject` with the rule `closed_dependency_not_planned`, and the body stays as it is

### Requirement: The return of a refused item names the reason
The triage premise step SHALL record the reason of a `reject` in `premise.reason`, and SHALL record none for a `pass`. The comment with which the stage job returns a refused item to New SHALL hold that reason.

#### Scenario: The return of an item with a dependency closed as not planned
- **WHEN** the stage job starts for an item that the triage refused because its dependency closed as not planned
- **THEN** its comment names that dependency and says that it closed as not planned
