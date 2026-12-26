# roadmap-triage-premise Specification Delta

## ADDED Requirements

### Requirement: The triage judges no claim about the code
The triage premise step SHALL judge only the text outside the job blocks, the dependencies of the item and the state of each one, and SHALL read no file of the repository. The stage job SHALL return an item with a false claim about a class field to New also when the record holds `premise.verdict` `pass`.

#### Scenario: An absence phrase beside a method that exists
- **WHEN** a line of an item says that `RoundPause.before_round` has no caller, and the class defines that method
- **THEN** `resolve_premise_rule` returns `pass` with the rule `none`

#### Scenario: A false absence in an item that the triage passed
- **WHEN** the record holds `premise.verdict` `pass`, the body says that `PullStatus.labels` is absent, and the staging commit defines the field
- **THEN** the stage job returns the item to New, and its comment quotes the line of the probe

### Requirement: The return of a refused item names the reason
The triage premise step SHALL record the reason of a `reject` in `premise.reason`, and SHALL record none for a `pass`. The comment with which the stage job returns a refused item to New SHALL hold that reason.

#### Scenario: The return of an item with a dependency closed as not planned
- **WHEN** the stage job starts for an item that the triage refused because its dependency closed as not planned
- **THEN** its comment names that dependency and says that it closed as not planned
