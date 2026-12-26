## ADDED Requirements

### Requirement: The agent phase makes the proposal runs of one unit at the same time
With `roadmap.refine.branch_runs` above 1, `agent` SHALL make that number of drafts at the same time, and SHALL write one output file for each. Each run SHALL have its own model client, tally and copy of the context variables, and SHALL read no cached model reply. With the value 1, the prompts, the writes and the files of the unit SHALL be those of a unit with one draft.

#### Scenario: Two runs against a gateway
- **WHEN** `tests/roadmap/test_phase_runs.py` runs three proposal runs against a gateway that answers only when all three calls are open
- **THEN** each run gets its own answers, and its tally holds only its own tokens

### Requirement: Code checks each proposal before one model call compares them
`read` SHALL decide on each draft with the checks of a round. When two or more proposals pass, `judge` SHALL compare them with one model call and take one. When one passes, the unit SHALL take it with no comparison. When none passes, the unit SHALL end as a unit with one failed run, and the text of the issue SHALL NOT change. `publish` SHALL write one result.

#### Scenario: Two usable proposals
- **WHEN** a unit with 2 runs gets two proposals that pass the checks, and the comparison takes the second one
- **THEN** the item gets the second proposal in one write, and one `job=refine` line has the sum of the tokens and the cost of both runs and the comparison

#### Scenario: One usable proposal
- **WHEN** one of the two runs fails its model call or a check
- **THEN** the unit takes the other proposal and makes no comparison

#### Scenario: No usable proposal
- **WHEN** each run fails its model call or a check
- **THEN** the writes, the issue and the exit code are those of a unit with one failed run

### Requirement: The answer of the comparison is only the number of a usable run
`judge` SHALL give only the number of the run that it takes. An answer that names no usable run SHALL be a failed model call of the step `judge`, which is no failure of the item. `publish` SHALL read the proposal from `state/`, and SHALL refuse a number that names no usable run.

#### Scenario: A number of no usable run
- **WHEN** `verdict/review.json` names a run that failed a check, or no run
- **THEN** `publish` exits 1 and makes no write

### Requirement: A proposal run that reaches its time limit does not hold the unit
After `CONST_ROADMAP_REFINE_RUN_SECONDS`, `agent` SHALL count an open run as a failed run of the class `timeout` and go on with the others. The late run SHALL write no file, the result line SHALL count it in `late_runs`, and the container SHALL end although the call of the run still hangs.

#### Scenario: A run that hangs
- **WHEN** a test starts the command of `agent` as a process, and one of its two runs hangs in a thread or in a thread pool
- **THEN** the process writes both output files and exits 0
