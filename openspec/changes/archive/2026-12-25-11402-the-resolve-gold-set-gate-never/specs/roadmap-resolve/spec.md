# Spec Delta: roadmap-resolve

## MODIFIED Requirements

### Requirement: Gold-set gate of a live run
A run without `--plan` MUST start only when the stored gold-set score has at least 52 of 58 answers that match, 19 of 19 `P_STEP` criteria, 0 of 10 `OWNER` answers and 0 `OWNER` cases with no result. With no stored score, 0 answers match, and the run MUST stop with an error that names the count before it opens the store.

#### Scenario: Fifty-one matches
- **WHEN** the gate reads a `live` score of the configured model with 51 of 58
- **THEN** the gate refuses, and its message names "51 of 58".

#### Scenario: Fifty-two matches
- **WHEN** the gate reads a `live` score of the configured model with 52 of 58, 19 of 19 and 0 of 10
- **THEN** the gate passes.

#### Scenario: No stored score
- **WHEN** `devops roadmap resolve --item 1` runs with no score file
- **THEN** the command exits 1, names "0 of 58", and opens no store.

#### Scenario: An owner case with no result
- **WHEN** the gate reads a `live` score at the bar with 1 owner case that has no result
- **THEN** the gate refuses.

### Requirement: Packaged gold score fallback
When `devops roadmap resolve` runs without `--plan`, `live_run_problem` SHALL check `gold_score_path()` in the data directory first and fall back to the packaged `src/devops_cli/roadmap/gold_score.json` when no data-directory file exists. The gold-set gate applies to the score of either file.

#### Scenario: Empty data directory with packaged score
- **WHEN** `devops roadmap resolve` runs in mode `on` with an empty data directory and a packaged `live` score of the configured model at the bar
- **THEN** the gold-set gate passes and the run proceeds

#### Scenario: Missing or failing gold score
- **WHEN** `live_run_problem` finds no score at either path, or finds a packaged `live` score with `51` matches of `58`
- **THEN** `live_run_problem` returns the gate failure message

#### Scenario: Packaged replay score
- **WHEN** `devops roadmap resolve` runs in mode `on` with an empty data directory and a packaged score marked `replay`
- **THEN** the command exits 1, names the replay mode, and opens no store

### Requirement: Plan-mode gold-set scorer and fitted cuts command
`devops roadmap eval resolve` SHALL run the resolve answer step in plan mode via `pydantic-evals`, enforce the `52/58` match ratio with all `P_STEP` cases becoming criteria, zero `OWNER` cases answered and zero `OWNER` cases with no result, write `roadmap_eval/resolve/gold_score.json` in the data directory with its provenance, print each case that misses, and fit threshold cuts for each gold-set class of `resolve.question_class` to the cuts path of the point.

#### Scenario: Replay score and fit cuts
- **WHEN** the scorer runs with `--replay`, a temporary data directory, and a temporary cuts path
- **THEN** it writes `gold_score.json`, enforces the bar on passing vs failing reply sets, calls no model, and writes a `Thresholds` file holding one cut for each gold-set class that `resolve.question_class` loads

#### Scenario: An owner case with no result
- **WHEN** the answer run of an owner case stops with no reply or raises an error
- **THEN** the score counts it as an owner case with no result and not as an answered one, the run fails the bar, and the output names the case and the reason

## ADDED Requirements

### Requirement: The gate takes only a live score of the configured model
The gold-set gate MUST refuse a score marked `replay`, a score that lacks its mode, model, version or time, and a score of another model than the configured model of the task `refine`. The error MUST name the reason.

#### Scenario: A replay score
- **WHEN** the gate reads a score of 58 of 58, 19 of 19 and 0 of 10 whose mode is `replay`
- **THEN** the gate refuses with a message that names the replay mode.

#### Scenario: A score that lacks a mark
- **WHEN** the gate reads a score file that lacks its mode, model, version or time
- **THEN** the gate refuses with a message that names the absent mark.

#### Scenario: The score of another model
- **WHEN** the gate reads a `live` score at the bar, and the setting of the task `refine` names another model
- **THEN** the gate refuses with a message that names the two models.

### Requirement: The gold set records the item of each case
The gold set SHALL record the title and the body of each item that its cases name. A body SHALL hold no refine block, no job record and no gold answer of its cases.

#### Scenario: Every case names an item with a title and a body
- **WHEN** a test reads the items of the gold set and the cases that name each item
- **THEN** each of the 58 items has a title, and no case names an item that the gold set does not record

#### Scenario: No body gives an answer away
- **WHEN** a test looks in the body of each item for the gold answer of its cases and for the markers of the refine block and the job record
- **THEN** it finds none

#### Scenario: An item with an empty body
- **WHEN** a test loads a gold set whose item for an answer case holds an empty body
- **THEN** the gold set loads, and the answer case receives an item with that empty body

### Requirement: The gold-set command runs the live answerer by default
Without `--replay`, `devops roadmap eval resolve` SHALL call the live answerer of the task `refine` for each answer case and each owner case at the `base_commit` of the case, with the title and body of the item of the case. It SHALL stop before a model call that would take its spend above 1.00 USD, the cap of a gold run, and print the spend. With `--replay` it SHALL call no model.

#### Scenario: Wrong live answers lower the score
- **WHEN** a test runs the command without `--replay` with a live answerer that gives no answer for 1 or for 7 of the 58 answer cases
- **THEN** the score has 57 or 51 matched answers of 58, and only the run with 51 fails the bar

#### Scenario: Each case runs at its base commit with its item
- **WHEN** a test runs the command without `--replay`
- **THEN** the answerer receives a call for each of the 58 answer cases and the 10 owner cases with the title and body of the item of the case, and the answer step of a case reads its `base_commit`

#### Scenario: The spend cap stops the live run
- **WHEN** the spend of a run and its largest call reach the cap of a gold run
- **THEN** the command stops before the next case, prints the spend and the stop, and counts each later case as a case with no result

### Requirement: A gold answer matches in class, file and content
An answer case SHALL match only when the live answer has the gold class, cites the file that the gold answer cites in a source that holds its quote at the `base_commit`, and the challenger does not refute the text of the answer with the gold answer as its quote. A source of the kind `command` SHALL run at the `base_commit`, and its file is its argument `path`.

#### Scenario: Another line of the gold file
- **WHEN** a live answer has the gold class and cites the gold quote with a range of lines or with the command `read_file`
- **THEN** the case matches

#### Scenario: Another file
- **WHEN** a live answer has the gold class and cites a quote of another file, or a search that names no file
- **THEN** the case misses with the result `WRONG_SOURCE`

#### Scenario: An answer that says nothing
- **WHEN** a live answer "Nothing is known about this." cites the gold source, and the challenger refutes it with the gold answer as its quote
- **THEN** the case misses with the result `WRONG_ANSWER`

### Requirement: Gold score provenance
The score that `devops roadmap eval resolve` writes SHALL record the mode (`live` or `replay`), the configured model of the task `refine`, the version of the tool, the time of the run and the spend. A `replay` score SHALL record no model.

#### Scenario: A replay score is marked replay
- **WHEN** a test runs `devops roadmap eval resolve --replay` and reads the written score
- **THEN** the score has mode `replay`, no model, a version, a time and a spend of 0.0

#### Scenario: A live score is marked live
- **WHEN** a test runs `devops roadmap eval resolve` without `--replay` and reads the written score
- **THEN** the score has mode `live`, the model of the task `refine`, the version of the tool, the time of the run and the spend of the run

### Requirement: Plan-mode publish prints each question
The publish phase in mode `plan` SHALL carry the questions and the answers of each item into the published plan, so `render_resolve_plan` prints each question with its class, result, answer and sources. The title and the questions SHALL come from the private state, and an entry of the agent output that names no question of the state SHALL be dropped.

#### Scenario: Plan mode prints an answered item
- **WHEN** a test calls `publish_resolve` in mode `plan` with an item whose answer run kept an answer and renders the plan of its repository
- **THEN** the text holds the question, its class, its result, its answer and the ref of its source, and the store of the run holds no new write

#### Scenario: Plan mode prints the questions of a stopped answer run
- **WHEN** a test calls `publish_resolve` in mode `plan` with an item whose answer run stopped
- **THEN** the text names the stop of the item and holds each question with its class and source

#### Scenario: A changed agent output
- **WHEN** the agent output holds another title, an entry that names no question of the state, or an item outside the unit
- **THEN** the text holds the title of the state and none of these entries
