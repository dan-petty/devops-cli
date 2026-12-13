# roadmap-soft-cap-points Specification

## Purpose

The soft caps of fix-checks, fix-conflict and refine are decision points of the registry. Each extension writes a `decision` line, the run that ends the work writes the `decision outcome` line, and one loader gives each cap its value.

## Requirements

### Requirement: The fix-checks soft cap asks its point and records an outcome
The fix-checks repair soft cap SHALL ask the decision point `implement.repair_rounds` before it extends a round, and the run that reads the end of the work SHALL write one outcome line for the id.

#### Scenario: Round at the soft cap turns the check green
- **WHEN** a confirmed round reaches the soft cap with fewer errors than the round before, and a later run finds the check green
- **THEN** the first round writes one `decision` line with the band `continue` and keeps its id in `fix_checks.decision_id`, and the later run writes one `decision outcome` line with the same id and the result `success` and clears the id

#### Scenario: Plan at the soft cap
- **WHEN** a round that is not confirmed reaches the soft cap
- **THEN** it writes no `decision` line and no id

### Requirement: The fix-conflict soft cap asks its point and records an outcome
The fix-conflict soft cap SHALL ask the decision point `fix_conflict.soft_cap_rounds` before it extends a round, and the run that reads the end of the work SHALL write one outcome line for the id.

#### Scenario: Round at the soft cap clears the conflict
- **WHEN** a confirmed round reaches the soft cap with fewer conflict files than the round before, and a later run finds no conflict file
- **THEN** the first round writes one `decision` line with the band `continue` and keeps its id in `fix_conflict.decision_id`, and the later run writes one `decision outcome` line with the same id and the result `success`

### Requirement: The refine try soft cap asks its point and records an outcome
The refine try soft cap SHALL ask the decision point `refine.max_tries` before it extends a try, and the round that ends the tries SHALL write one outcome line for the id.

#### Scenario: Extended try sets the item Ready
- **WHEN** a refine round at the soft cap extends because the open findings of the review fall, and a later round sets the item Ready
- **THEN** the extending round writes one `decision` line with the band `continue` and keeps its id in `refine.decision_id`, and the later round writes one `decision outcome` line with the same id and the result `success`

### Requirement: An extended run that misses its goal records a failure
An extended run that ends without its goal SHALL write a `decision outcome` line with the result `failure` for each id that it holds.

#### Scenario: Extended run ends short of its goal
- **WHEN** an extended fix-checks, fix-conflict or refine run stops at a cap, or the step `failed` ends it
- **THEN** the run that reads the end writes one `decision outcome` line with the result `failure` for each stored id and clears the ids

### Requirement: The decision id waits in the job record until the end
The id of an extension SHALL stay in the job record of the item until the run that ends the work settles it, and a second extension SHALL add its id.

#### Scenario: Two extensions of one run of work
- **WHEN** a second round extends the soft cap before the check is green
- **THEN** the record holds both ids, comma separated, and the end writes one outcome line for each

### Requirement: The registry holds the 3 points within its series bound
The registry SHALL hold the points `implement.repair_rounds`, `fix_conflict.soft_cap_rounds` and `refine.max_tries`, each with the bands `continue`, `review` and `flag` and rule mode, and its label sets SHALL stay within `CONST_ROADMAP_DECISION_POINT_MAX_SERIES`.

#### Scenario: Catalogue holds the 3 points
- **WHEN** the registry loads
- **THEN** it holds the 3 points, and its label sets are at most the bound

### Requirement: The 3 points start in mode rule
The default of `roadmap.decisions` SHALL map the 3 points to the mode `rule`.

#### Scenario: No user value for the decision modes
- **WHEN** `roadmap.decisions` has no set value
- **THEN** `chain_of` returns a chain in the mode `rule` for each of the 3 points

### Requirement: Each cap takes its value from one loader
Each of the 3 caps SHALL take its value from `soft_cap_defaults.json` through `soft_cap_value`, a set setting SHALL pin it, and no value SHALL pass the lower of the file ceiling and the hard cap of the code. The setting of the fix-checks cap SHALL be `roadmap.fix_checks.soft_cap_rounds`. The file SHALL hold one signal for each cap and no other.

#### Scenario: No setting set
- **WHEN** the settings of the 3 caps have no set value
- **THEN** `soft_cap_value` returns the file value of each signal

#### Scenario: Pin above the hard cap of the code
- **WHEN** `roadmap.fix_checks.soft_cap_rounds` is set to 12 and the hard cap of fix-checks is 5
- **THEN** `soft_cap_value` returns 5

#### Scenario: Pin above the file ceiling
- **WHEN** `roadmap.fix_conflict.soft_cap_rounds` is set to 9 and the file ceiling is 4
- **THEN** `soft_cap_value` returns 4

### Requirement: The fix-checks soft cap reads the setting of the step
The step `fix-checks` SHALL take its soft cap from `roadmap.fix_checks.soft_cap_rounds`, and MUST NOT take it from `roadmap.implement.repair_rounds`. With no set value the soft cap SHALL be 3 rounds.

#### Scenario: An agent round count of 6 does not pin the soft cap
- **WHEN** `roadmap.implement.repair_rounds` is 6, `roadmap.fix_checks.soft_cap_rounds` has no set value, and a confirmed pull request at 3 rounds reports fewer errors than its record
- **THEN** the round runs and writes one `decision` line for the point `implement.repair_rounds` with the band `continue`

#### Scenario: The new setting pins the round that asks the point
- **WHEN** `roadmap.fix_checks.soft_cap_rounds` is 4, and a confirmed pull request at 3 rounds reports fewer errors than its record, and then at 4 rounds it reports fewer errors again
- **THEN** the round at 3 asks no point and writes no `decision` line, and the round at 4 writes one `decision` line with the band `continue`

#### Scenario: The new setting stops the round at its value
- **WHEN** `roadmap.fix_checks.soft_cap_rounds` is 4 and a confirmed pull request at 4 rounds reports no fewer errors than its record
- **THEN** the step stops with `Soft cap reached (4 rounds) without error reduction` and writes one `decision` line with the band `flag`

### Requirement: The agent takes its hook-repair rounds from its own setting
The agent of an implement or fix-checks Job SHALL take its hook-repair rounds from `roadmap.implement.repair_rounds`, and MUST NOT take them from `roadmap.fix_checks.soft_cap_rounds`.

#### Scenario: The agent allows 6 hook-repair rounds
- **WHEN** `roadmap.implement.repair_rounds` is 6 and `roadmap.fix_checks.soft_cap_rounds` is 2
- **THEN** the agent sends a failed hook back into the same conversation 6 times before it stops the run
