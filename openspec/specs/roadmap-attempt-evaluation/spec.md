# roadmap-attempt-evaluation Specification

## Purpose

Optional post-attempt evaluation step emitting deterministic run facts and decision-model cause answers on `roadmap job evaluation:` lines and reporting cause shares in `devops roadmap eval grades` (#5525).

## Requirements

### Requirement: Off mode writes no evaluation line
The setting `roadmap.<job>.evaluate` SHALL default to `off`, and the evaluation step SHALL write no evaluation line in that mode.

#### Scenario: An off stage attempt writes no evaluation line
- **WHEN** a stage attempt ends with `roadmap.stage.evaluate` set to `off`
- **THEN** no `roadmap job evaluation:` line is logged and `roadmap job result:` fields match baseline

### Requirement: Evaluate setting validation and sample default
The settings loader SHALL accept only `off`, `failures`, `sample`, or `all` for `roadmap.<job>.evaluate` with explicit validation naming the setting and accepted values, and `roadmap.<job>.evaluate_sample` SHALL default to `0.1`.

#### Scenario: Invalid evaluate mode rejected
- **WHEN** `roadmap.stage.evaluate` is set to `always`
- **THEN** validation fails naming `roadmap.stage.evaluate` and `off`, `failures`, `sample`, `all`

### Requirement: Deterministic run facts and bounded evaluation log lines
The run-facts builder SHALL count tool calls by name, repeated reads, repeated searches (including `grep` and `list_files`), tool errors, phase timings/sizes, start context tokens, and open findings from agent traces when available, writing `unknown` on evaluation lines when a count is unavailable; evaluation log lines SHALL sanitize names to at most 64 `[A-Za-z0-9_.-]` characters (falling back to `other`) while carrying `job`, `repo`, `item`, and `attempt`.

#### Scenario: Evaluation line sanitizes invalid names
- **WHEN** an answer contains spaces or exceeds 64 characters
- **THEN** the emitted `roadmap job evaluation:` line writes `other` for the sanitized name and retains `job`, `repo`, `item`, and `attempt`

#### Scenario: Stage Coder run records trace facts and missing sources log unknown
- **WHEN** a stage Coder run calls tools and fails or finishes, or an attempt has no trace (such as Kilo or a pre-agent failure)
- **THEN** the Coder outcome stores `facts` from `RunTrace.absorb` and forwards them to evaluation while unavailable counts render as `unknown`

### Requirement: Safe fallback and eval grades cause shares
Decision-model failures SHALL leave job results, records, issues, and branches unchanged while recording `outcome=unavailable`, and `devops roadmap eval grades` SHALL report cause shares only for jobs with 5 or more evaluated attempts.

#### Scenario: Five evaluated stage attempts vs four implement attempts
- **WHEN** Loki holds 5 evaluated stage attempts (3 `unclear_issue`, 2 `missing_context`) and 4 evaluated implement attempts
- **THEN** `eval grades` prints stage shares `unclear_issue` `0.6` and `missing_context` `0.4` and prints no cause share for implement

### Requirement: Offline calibration report of attempt evaluation questions
`devops roadmap eval calibrate --cases <folder>` SHALL read `bar.json` and one JSON file per attempt offline with no model request, split cases into failure-class stratified halves via `decision_fit.halves`, fit a probability floor cut per half, compare unfloored held-out agreement against failure-class and run-facts baselines via `pydantic_evals`, and print one JSON object with `attempts`, `retained`, and `removed` (#8496).

#### Scenario: Calibrating the labelled offline fixture
- **WHEN** `uv run devops roadmap eval calibrate --cases tests/fixtures/roadmap_eval/calibration` runs with the network floor active
- **THEN** the command exits 0 and prints JSON with `attempts: 12`, retained `cause` (`name`, `agreement`, `cut`), and removed entries with reasons `no fitted cut`, `no gain over the failure class`, and `no gain over the run facts`

### Requirement: Attempt kill handler holds SIGINT while stopping seam children
`_raise_killed` SHALL hold `SIGINT` with `SignalHold` while running `_stop_seam_children(signal.SIGTERM)` and restore the previous `SIGINT` handler before raising `AttemptKilled`, so a `Ctrl+C` during teardown does not cut child cleanup short.

#### Scenario: SIGINT during SIGTERM attempt stop does not abort child cleanup
- **WHEN** `SIGINT` arrives while `_raise_killed` runs `stop_children(signal.SIGTERM)` inside `sigterm_raises()`
- **THEN** `stop_children` runs to completion, the previous `SIGINT` handler is restored, and `AttemptKilled` is raised

### Requirement: A block that SIGTERM stops ends as a kill
After SIGTERM came in a block of `sigterm_raises`, the block SHALL end with `AttemptKilled`, also when code in the block changed that exception into another `Exception` or caught it. `raise_if_killed` SHALL raise `AttemptKilled` when SIGTERM came in the block that runs, and SHALL do nothing before and after that block.

#### Scenario: A serializer changes the exception
- **WHEN** SIGTERM comes while pydantic-core runs a serializer in the block, and the block ends with `PydanticSerializationError`
- **THEN** `AttemptKilled` leaves the block with the exit status 143, its cause is that error, and the handler before the block is back

#### Scenario: The block catches the exception
- **WHEN** code in the block catches `AttemptKilled` and goes on
- **THEN** `raise_if_killed` raises `AttemptKilled` in the block, the block ends with `AttemptKilled`, and `raise_if_killed` does nothing after it

#### Scenario: The agent phase of a stage Job
- **WHEN** SIGTERM comes in a serializer while the stage agent runs and its time budget is not spent
- **THEN** the phase ends with a kill of class `evicted` and the exit status 75, and writes no outcome
