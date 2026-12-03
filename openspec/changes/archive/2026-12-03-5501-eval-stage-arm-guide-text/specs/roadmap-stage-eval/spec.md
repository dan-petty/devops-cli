## ADDED Requirements

### Requirement: The arm option defaults to arm A
`devops roadmap eval stage` SHALL accept `--arm A` or `--arm B` for the live run and MUST use arm A when no arm is given. Arm A SHALL give the planner the input of the stage job with no guide text.

#### Scenario: No arm option
- **WHEN** the live run plans one golden case with no `--arm` option and a fake model that records the planner input
- **THEN** the recorded input holds no guide text and the result row names arm A

### Requirement: Arm B adds the guide text to the planner input
Arm B SHALL add the guide text of `proposal.md`, `tasks.md`, `design.md` and the spec delta to the instructions of each plan call, and SHALL add nothing to the other calls of the run.

#### Scenario: Arm B with a fake model
- **WHEN** the live run plans one golden case with `--arm B` and a fake model that records the planner input
- **THEN** the recorded input holds the guide text of the four parts and the result row names arm B

### Requirement: The guide text comes from one docs file
The live run SHALL read the guide text from one docs file, `docs/roadmap/stage-guide.md` by default or the file that `--guide` names, and the guide text MUST NOT depend on the golden case. A guide file that cannot be read SHALL stop the run with an error that names the file.

#### Scenario: Two cases share the guide text
- **WHEN** the guide loader reads a temporary docs file with new text and arm B plans two different golden cases with a fake model
- **THEN** the input of both calls holds the new text and holds no text of the default guide file

### Requirement: Each result row names its arm
Each result row of the stored report SHALL name the arm of its run, the problems that each gate found in its first reply and the rules of the plan check that its first reply broke. A stored row with no arm MUST read as arm A.

#### Scenario: Two arms in one report
- **WHEN** one arm A row and one arm B row are stored in one report and a row with no arm is read
- **THEN** each stored row names its arm and the row with no arm reads as arm A

### Requirement: A pass is a first reply with no gate problem and no plan check problem
The arms analysis SHALL count a case as a pass only when its first reply finds no problem in any gate and no problem in the rules of the plan check, and SHALL count a case with no first reply as a fail.

#### Scenario: First reply with a gate problem
- **WHEN** a stored result row holds one gate problem in its first reply
- **THEN** the analysis counts the case as a fail

#### Scenario: First reply with a plan check problem
- **WHEN** a stored result row holds one plan check problem and no gate problem in its first reply
- **THEN** the analysis counts the case as a fail

### Requirement: The arms form gives the exact McNemar p and the lift
`devops roadmap eval stage arms <report> ...` SHALL pair the cases that have a row in arm A and a row in arm B, SHALL take the majority result of the repeats of a case, and SHALL print the two-sided exact McNemar p and the lift of arm B in percentage points. It SHALL give a p of 1 when no pair is discordant.

#### Scenario: Fixed discordant pairs
- **WHEN** the analysis reads 51 pairs, with 12 that pass in arm B only and 4 that pass in arm A only
- **THEN** it gives a p of 0.0768 to four decimal places and a lift of 15.7 points

### Requirement: Arm B leaves the change folder as it is
Arm B SHALL NOT change the files that the stage job writes for the same reply of the model.

#### Scenario: Same change folder in both arms
- **WHEN** arm A and arm B plan one golden case with the same fake reply
- **THEN** the change folder of both runs holds the same files and the same text

### Requirement: The arm option applies to the live run only
`devops roadmap eval stage` SHALL refuse `--arm B` with the replay, the record option and the compare form, and SHALL name the option in its error.

#### Scenario: Arm B with the replay
- **WHEN** `devops roadmap eval stage --replay --arm B` runs
- **THEN** it exits 1 and the error names the `--arm` option
