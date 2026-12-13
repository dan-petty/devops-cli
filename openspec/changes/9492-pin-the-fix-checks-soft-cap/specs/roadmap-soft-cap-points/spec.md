# Spec Delta

## ADDED Requirements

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

## MODIFIED Requirements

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
