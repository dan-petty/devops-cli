# roadmap-intake-jev Specification

## Purpose
Intake can ask TypeSafe Jev, a decision model with calibrated answers, for the fixed-list fields of a proposal in place of the `triage` model. This capability keeps Jev behind a setting that is `off` by default, lets the mode `shadow` record the answers of Jev beside those of the `triage` model, makes a Jev failure fall back to the `triage` model, keeps a duplicate verdict a flag, and compares Jev with the `triage` model offline and from the shadow records before anyone sets the mode `on`.

## Requirements

### Requirement: Jev decides the proposal fields
With `roadmap.intake.jev` set to `on`, intake SHALL ask Jev through `build_agent` using one output model holding `IntEnum` rubrics (`ValueLevel`, `EffortLevel`), pick-one `type`, and `list` field `duplicates`, without `priority` or `asyncio.run`. Setting `off` SHALL not call Jev, and `off` SHALL remain the default.

#### Scenario: Jev gives the fields
- **WHEN** the setting is `on` and Jev answers with a confidence of 0.90 or more
- **THEN** the proposal holds the type, Value and Effort of the answers, `ModelProposal.priority` defaults to empty unless set, and the `triage` model is not called

#### Scenario: The title gives the type
- **WHEN** the title of the candidate has a Conventional Commit type
- **THEN** the request holds no type question

#### Scenario: The setting is off
- **WHEN** the setting is `off`
- **THEN** `build_intake_model()` returns the model of the `intake` task and no Jev request is made

#### Scenario: The old bool is refused
- **WHEN** the setting is the bool `true`
- **THEN** the settings fail to validate

#### Scenario: The variable sets the mode
- **WHEN** the variable `DEVOPS_CLI_ROADMAP_INTAKE_JEV` is `shadow`
- **THEN** the loaded setting is `shadow`

#### Scenario: Enum and list answers
- **WHEN** `JevFake` answers `value`, `effort`, `type`, and one shortlist option in `duplicates`
- **THEN** `JevIntakeModel.propose` populates `ModelProposal` with the matching level names, type label, and possible duplicate without calling the triage model

### Requirement: A Jev failure falls back to the triage model
When the setting is `on` and a Jev request fails, times out, misses an asked answer (`UnexpectedModelBehavior`), or gives a choice or score confidence below 0.60, intake SHALL fall back to the `triage` model, log a warning, and count `fallback`, raising no `KeyError`. A Jev proposal SHALL count `jev` per asked field.

#### Scenario: Jev is unavailable
- **WHEN** the gateway answers a Jev request with status 503
- **THEN** the `triage` model decides the proposal and the fields count `fallback`

#### Scenario: Jev is not sure
- **WHEN** a choice or score answer has a confidence of 0.40
- **THEN** the `triage` model decides the proposal

#### Scenario: Partial reply of intake
- **WHEN** `JevFake` omits one of the asked intake answers
- **THEN** `JevIntakeModel.propose` falls back to the `triage` model without raising `KeyError`

### Requirement: A Jev duplicate verdict only flags
A nearest item SHALL be the possible original only when its yes/no probability reaches 0.90. Intake SHALL place the candidate as it does for the `triage` model, and SHALL never close an issue or drop a candidate for a Jev verdict.

#### Scenario: An item reaches the bar
- **WHEN** Jev answers 0.90 for a nearest item
- **THEN** the decision names the item as the possible original, the outcome is to place the candidate, and no issue is closed

#### Scenario: An item stays below the bar
- **WHEN** Jev answers 0.85 for every nearest item
- **THEN** the decision names no possible original

### Requirement: The comparison with the triage model
`devops roadmap eval jev` SHALL run the duplicate cases of the intake evaluation set and the label cases through the `triage` model and through Jev without a fallback, SHALL print the false duplicates of each model first, then the agreement of each label field with the labels of the closed issues, and SHALL end with a verdict on the setting. It SHALL send no GitHub and no embedding request. It SHALL stop before its first call when it needs more calls than `--max-calls`.

#### Scenario: Jev flags every neighbour
- **WHEN** Jev answers 0.90 for the item of each case
- **THEN** the report counts one false duplicate for each case that a person judged new

#### Scenario: The run needs too many calls
- **WHEN** the run needs more calls than `--max-calls`
- **THEN** the command exits with code 2 and makes no call

### Requirement: Shadow mode answers beside the triage model
With `shadow`, intake SHALL use the `triage` model for every label and flag, ask Jev the non-priority questions once after the `triage` reply is accepted, and change no label, flag, comment, or placement regardless of Jev's answers or errors.

#### Scenario: Jev differs on every field
- **WHEN** the setting is `shadow` and Jev answers another type, Value, Effort and a flag
- **THEN** the decision shows the type, priority, Value, Effort and possible duplicate of the `triage` model

#### Scenario: Jev fails in shadow
- **WHEN** the setting is `shadow` and the gateway answers a Jev request with status 503
- **THEN** the candidate is placed as with `off`, the issue gets no shadow mark, and each asked field counts `jev_error`

#### Scenario: A triage reply is unusable
- **WHEN** the setting is `shadow` and the `triage` model gives no usable reply
- **THEN** intake sends no Jev request for the candidate

#### Scenario: A candidate holds a secret
- **WHEN** the setting is `shadow` and the body of a new candidate holds a token that the secret scan finds
- **THEN** intake raises a security error and sends no `triage` request and no Jev request

### Requirement: Shadow mode records the observation in the job record
In mode `shadow`, the placement of a candidate SHALL write the mark `intake.jev_shadow` in the job record of the issue, in the same write as the Priority. The mark SHALL hold the time of the proposal and, for each asked field (`type`, `value`, `effort`, `duplicate`), the Jev answer, its probability and the `triage` answer. It SHALL hold no text of the issue.

#### Scenario: A placement records the answers
- **WHEN** the setting is `shadow` and intake places a candidate
- **THEN** the job record of the issue holds the mark with the answers and probabilities of type, Value and Effort

#### Scenario: A neighbour stays below the bar
- **WHEN** Jev answers 0.40 for the one nearest item
- **THEN** the duplicate field holds an empty Jev answer and the probability 0.40

#### Scenario: The mark holds no issue text
- **WHEN** a candidate with a title and a body is placed in mode `shadow`
- **THEN** the mark holds none of the words of the title and the body

### Requirement: The duplicate field of the record shows the probability
In the mark, the Jev answer of the duplicate field SHALL be the nearest item whose probability reaches 0.90, or empty. Its probability SHALL be the highest probability of any nearest item. The `triage` answer SHALL be the checked possible original, or empty.

#### Scenario: A neighbour reaches the bar
- **WHEN** Jev answers 0.90 for the one nearest item and the `triage` model names the same item
- **THEN** the duplicate field holds that item number in both answers and the probability 0.90

### Requirement: Shadow mode counts the agreement of Jev
In mode `shadow`, intake SHALL count each asked field of each candidate with the labels `field` (`type`, `value`, `effort`, `duplicate`) and `outcome` only: `agree` when the Jev answer equals the `triage` answer, `differ` when it does not, and `jev_error` when Jev gave no answer. Mode `shadow` SHALL write at most 15 series.

#### Scenario: Jev agrees on two fields
- **WHEN** Jev answers the Value and Effort of the `triage` model and another type
- **THEN** the counter holds `agree` for value and effort and `differ` for type

### Requirement: One counter for the Jev fields of both modes
Mode `shadow` SHALL count in the counter of mode `on`, `devops_cli_roadmap_intake_jev_fields_total`, and intake SHALL add no second counter for the Jev fields. The counter SHALL have at most 25 series over both modes: 5 fields and 5 outcomes.

#### Scenario: Both modes count in one counter
- **WHEN** one candidate is planned in mode `shadow` and one in mode `on`
- **THEN** the shadow points hold only `agree`, `differ` or `jev_error`, the points of mode `on` hold only `jev` or `fallback`, and no other intake Jev metric is exported

### Requirement: The report of the shadow records
`devops roadmap eval jev --from-shadow` SHALL join `intake.jev_shadow` marks with current labels and legacy `priority` marks, score `effort` against merged closing-PR changed lines (`changes` sum), record changed files, fit or load Low/Medium/High edges via `effort_signal_edges.json`, state the >=100 closed-item bar before the data, and make no model request or write.

#### Scenario: A person changes a label
- **WHEN** Jev answered P1-High, the `triage` model answered P2-Medium, and a person set P1-High
- **THEN** the report counts one record where only Jev equals the final label

#### Scenario: No issue holds a mark
- **WHEN** no issue holds the mark
- **THEN** the report says so and names the setting `shadow`

#### Scenario: A dry run
- **WHEN** the command runs with `--from-shadow --dry-run`
- **THEN** it opens no store and makes no request

### Requirement: The shadow mark holds a probability from 0 to 1
`ShadowObservation.from_mark` SHALL raise `ValidationError` for a mark whose probability is above 1 or below 0. The report SHALL count such a mark as unreadable and SHALL go on with the other marks. A probability of 1.0 SHALL stay valid and SHALL fall in the last band.

#### Scenario: A mark above 1 or below 0
- **WHEN** a mark holds the probability 1.5 or -0.1 and another issue holds a valid mark
- **THEN** the report counts one unreadable mark and reads the valid mark

#### Scenario: A probability of 1
- **WHEN** a valid mark holds the probability 1.0
- **THEN** the report counts it in the last band

### Requirement: Shadow duplicate check
The shadow duplicate check SHALL read the nearest item only through `best_neighbour` from `intake_jev.py`, and SHALL NOT hold a `duplicate_of_` literal or an answer guard of kind `object`.

#### Scenario: Shadow duplicate answer name
- **WHEN** A test reads `_duplicate` in `intake_jev_shadow.py`.
- **THEN** The function calls `best_neighbour`, holds no `duplicate_of_` literal, and holds no `_answer_of` call whose kind is `object`.

### Requirement: Shadow answer error
`observation_of` SHALL raise `ShadowError` when a choice or score answer is missing or has a wrong kind.

#### Scenario: Missing priority answer
- **WHEN** `observation_of` receives a response with no `priority` answer.
- **THEN** `observation_of` raises `ShadowError`.

### Requirement: Shadow docstring
The docstring of `observation_of` SHALL name `ShadowError` as the error of a missing or wrong-kind choice or score answer, and SHALL state that the decision model refuses a partial reply.

#### Scenario: Docstring names the error and the model check
- **WHEN** A test reads the docstring of `observation_of`.
- **THEN** The docstring names `ShadowError` and does not say that a missing duplicate answer raises it.

### Requirement: Two-way halves fit, saved effort edges, and 100-item bar
The report SHALL split signal items with `halves`, fit 33rd and 67th percentile Low/Medium/High edges on each half and evaluate on the other, persist and load edges via `src/devops_cli/roadmap/effort_signal_edges.json`, and state before the data that Jev Effort goes further only if it matches the signal band at least as often as triage on at least 100 closed items with a signal.

#### Scenario: Halves check and saved edges loader
- **WHEN** the report fits on halves with a fixed seed or loads saved edges via its loader
- **THEN** both A-then-B and B-then-A checks are computed, saved edges load without refitting, and fewer than 100 signal items report the bar is not met

### Requirement: Priority-free Jev request and situation-only Value and Effort rubrics
`_questions` and `asked_fields` SHALL omit `priority`, `_rubric` strings SHALL NOT begin with `Low: `, `Medium:` or `High: `, and Value High SHALL NOT contain `or removes a recurring cost or risk`.

#### Scenario: Jev request omits priority and degree prefixes
- **WHEN** intake builds Jev questions and rubric strings
- **THEN** `priority` is absent from questions and `asked_fields`, no criteria string begins with a degree prefix, and Value High describes one dimension

### Requirement: Merged diff lines and changed files in shadow report
The `--from-shadow` report SHALL use `get_closing_pull`, `get_pull`, and `get_compare_files` to compute changed lines (`sum(file.changes)`) and `changed_files`, treating missing merged PRs or truncated compares as no signal.

#### Scenario: Merged PR compare gives primary and additional signals
- **WHEN** a closed item holds a shadow mark and a merged closing PR with two compared files (`changes` 100 and 50)
- **THEN** the report records 150 changed lines and 2 changed files

#### Scenario: No merged pull request or truncated compare counts as no signal
- **WHEN** a closed item has no closing PR or a truncated compare result
- **THEN** the item counts as `no_signal` and is excluded from the match share

### Requirement: The intake shadow text names the Jev pass-through
`docs/roadmap/intake.md` SHALL state that in mode `shadow` the title and issue go to OpenRouter through the Jev pass-through `/v1/systemone`, also when `ai.tasks.intake` runs on a local model, and that the pass-through cannot set `data_collection`.

#### Scenario: The docs check and the intake text test pass
- **WHEN** `uv run devops docs check` runs and the docs test reads `docs/roadmap/intake.md`
- **THEN** it exits 0, and the test asserts that the shadow text names OpenRouter, `/v1/systemone`, `ai.tasks.intake`, and that the pass-through cannot set `data_collection`
