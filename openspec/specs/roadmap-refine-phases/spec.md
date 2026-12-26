# roadmap-refine-phases Specification

## Purpose

Keep the model key and the GitHub App key of the refine unit in different containers, and hold the unit to the writes of its own item (ADR 0061).

## Requirements

### Requirement: The refine unit runs the refine engine in five ordered phases
`devops roadmap refine --job-item <n> --confirm --phase <phase> --work <folder>` SHALL run one phase of the unit of item `n` on the run folder, in the order `prepare`, `agent`, `read`, `judge` and `publish`. Each phase SHALL run its stage of the engine that a round in one process runs. `prepare`, `read` and `publish` SHALL ask no model. `--phase` and `--work` SHALL be given together, with `--job-item` and `--confirm`.

#### Scenario: Model calls and GitHub in each phase
- **WHEN** a test runs the five phases for a New item whose proposal defers one part
- **THEN** `agent` makes one model call and `judge` makes two, the other phases make none, only `prepare`, `read` and `publish` open the roadmap, and the item is Ready

#### Scenario: Same result as one process
- **WHEN** a test refines two equal items, the first in one process and the second on the phases, for each of these ends: Ready, a review with a finding, a deferred part, a question for a person, a split, a failed proposal call, a failed review call and a refused key in each model phase
- **THEN** the prompts, the writes in their order, the issues and the exit codes are equal

#### Scenario: An item that the rules make wait
- **WHEN** the phases run for an item that a round does not take
- **THEN** no model call happens, `publish` writes what the selection owes the item, and each phase exits 0

### Requirement: The MCP tool leaves out the options of the pod
The MCP tool `roadmap_refine` SHALL NOT publish the options `--phase` and `--work`, because the phases run only in the cluster pod.

#### Scenario: Options of the tool
- **WHEN** `tests/ai/mcp/test_mcp_tool_listing.py` reads the schema of the tool `roadmap_refine`
- **THEN** the schema holds `job_item`, and it holds no `phase` and no `work`

### Requirement: A model phase of refine holds no GitHub credential and makes no GitHub request
`agent` and `judge` SHALL stop before their first model call when the environment holds the App key, `GH_TOKEN` or `GITHUB_TOKEN`. They SHALL open no roadmap and no GitHub session. Their containers SHALL set `GIT_NO_LAZY_FETCH=1`, SHALL mount the clone read only and SHALL NOT mount the volume `state`.

#### Scenario: A credential in the environment
- **WHEN** `agent` or `judge` runs with one of the names of `CONST_GITHUB_AGENT_REFUSED_ENV` set
- **THEN** the phase exits 1 and names the variable, makes no model call and writes no output

### Requirement: The phases with the App key read a model output as data
`read` and `publish` SHALL read the output of a model phase with a size limit and no link, and SHALL refuse a file of another form, a file with an unknown key, a file for another item, a file with neither an answer nor a failure, and a review whose verdict does not agree with its findings. `publish` SHALL take the item, the repository, the draft and the decision from `state/`.

#### Scenario: An output that is not the answer for the item
- **WHEN** `out/draft.json` or `verdict/review.json` names another item, holds a list of writes, holds no answer, is a link, is longer than the limit, or is absent
- **THEN** the phase that reads it exits 1, and the unit makes no write after that

#### Scenario: A verdict that does not agree with its findings
- **WHEN** `verdict/review.json` holds the verdict `approved` with a finding, `refused` with no finding, or no verdict
- **THEN** `publish` exits 1 and makes no write

#### Scenario: Places that are no order of the compared issues
- **WHEN** an intake answer of `judge` gives a place below 0, a place above the number of the compared issues, or one place two times
- **THEN** the plan of the deferred part raises `PhaseOutputError`

#### Scenario: A failed model call
- **WHEN** the provider fails the call of `agent` or `judge`
- **THEN** the model phase exits 0 with the failure in its output, and `publish` records the failure on the item as a round does and exits 1, or 10 for a refused key

### Requirement: The refine unit makes only declared and capped writes for its item
`read` and `publish` SHALL write through `UnitWrites`. It SHALL refuse a kind of write that `UNIT_WRITE_CAPS` does not declare, a write above the cap of its kind, and a write to an issue that is not the item of the unit, an issue that the unit filed, or an issue that intake found for the same deferred part. A refused write SHALL send no request. The store of another repository, for a deferred part of the item, SHALL share the counts of the unit.

#### Scenario: Refused writes
- **WHEN** the store of the unit of one item gets a write for another item, each write kind that the unit does not declare, and a fourth new issue
- **THEN** each raises `PhaseOutputError` and the roadmap keeps its state

#### Scenario: The phases write through the store of the unit
- **WHEN** the command of `read` or `publish` runs with a stage that writes to another item, or with a cap that its own writes do not fit
- **THEN** the phase exits 1 and that write does not reach the roadmap

#### Scenario: Deferred parts of two repositories
- **WHEN** an item defers one part to its own repository and one to another repository, and the cap of `create_issue` is 1
- **THEN** `publish` files the first part, refuses the second one and exits 1

#### Scenario: A unit that stopped after it filed a deferred part
- **WHEN** a unit stops after GitHub made the issue of a deferred part and before the item records it, and the next unit runs its five phases
- **THEN** the next unit writes to that issue, files no second one, and makes the item Ready

#### Scenario: A new write method of the store
- **WHEN** `RoadmapStore` gets a write method that neither `UNIT_WRITE_CAPS` nor `REFUSED_WRITES` names
- **THEN** a test fails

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
