# Spec Delta: roadmap-resolve

## MODIFIED Requirements

### Requirement: Gold-set gate of a live run
A run without `--plan` MUST start only when the stored gold-set score is marked `live` with its model, version and time, and has at least 52 of 58 answers that match in class and source, 19 of 19 `P_STEP` criteria and 0 of 10 `OWNER` answers. With no stored score, 0 answers match, and the run MUST stop with an error that names the count before it opens the store. A score marked `replay`, and a score with no mode, model, version or time, MUST be refused with an error that names the reason.

#### Scenario: Fifty-one matches
- **WHEN** the gate reads a `live` score of 51 of 58 with a model, a version and a time
- **THEN** the gate refuses, and its message names "51 of 58".

#### Scenario: Fifty-two matches
- **WHEN** the gate reads a `live` score of 52 of 58, 19 of 19 and 0 of 10 with a model, a version and a time
- **THEN** the gate passes.

#### Scenario: No stored score
- **WHEN** `devops roadmap resolve --item 1` runs with no score file
- **THEN** the command exits 1, names "0 of 58", and opens no store.

#### Scenario: A replay score
- **WHEN** the gate reads a score of 58 of 58, 19 of 19 and 0 of 10 whose mode is `replay`
- **THEN** the gate refuses with a message that names the replay mode, even though the counts are at the bar.

#### Scenario: A score with no mark
- **WHEN** the gate reads a score whose mode, model, version or time is absent
- **THEN** the gate refuses with a message that names the absent mark.

### Requirement: Packaged gold score fallback
When `devops roadmap resolve` runs without `--plan`, `live_run_problem` SHALL check `gold_score_path()` in the data directory first and fall back to the packaged `src/devops_cli/roadmap/gold_score.json` when no data-directory file exists. The gate test of the gold-set gate applies to the score of either file.

#### Scenario: Empty data directory with packaged score
- **WHEN** `devops roadmap resolve` runs without `--plan` with an empty data directory and a packaged `gold_score.json` that is marked `live` with its model, version and time and holds 58 of 58
- **THEN** the gold-set gate passes and the run proceeds

#### Scenario: Missing or failing gold score
- **WHEN** `live_run_problem` finds no score at either path, or finds a packaged `live` score with `51` matches of `58`
- **THEN** `live_run_problem` returns the gate failure message

#### Scenario: Packaged replay score
- **WHEN** `live_run_problem` finds a packaged `gold_score.json` marked `replay` and no data-directory score
- **THEN** it returns the refusal that names the replay mode, and the run does not start

### Requirement: Gold set fixture and base-commit source verification
The repository SHALL hold the resolve gold set at `tests/fixtures/roadmap_eval/resolve/gold_answers.json` recording `rules_date` `"2026-12-03"`, zero `evidence` keys on any case, valid classes from `{K_TOOL, K_REC, K_DOC, K_BP, P_STEP, OWNER}`, case counts matching the gate constants in `src/devops_cli/config/constants.py`, a repository `source` path holding each answer case's exact `quote` at `base_commit`, and the title and body of each item that the cases name.

#### Scenario: Load gold set and check base-commit quotes
- **WHEN** tests load the gold set via `load_gold_set` and run `verify_gold_sources`
- **THEN** all cases pass schema and class validation, `rules_date` equals `"2026-12-03"`, no `evidence` key is present, all quotes exist at `base_commit`, and missing quotes are reported as failures

#### Scenario: Every case names an item with a title and a body
- **WHEN** a test reads the items of the gold set and the cases that name each item
- **THEN** each of the 58 items that the cases name has a non-empty title and a body string, and no case names an item that the gold set does not record

#### Scenario: An item with an empty body
- **WHEN** a test loads a gold set whose item for an answer case holds an empty body
- **THEN** the gold set loads, and the answer case receives an item with that empty body

### Requirement: Plan-mode gold-set scorer and fitted cuts command
`devops roadmap eval resolve` SHALL run the resolve answer step in plan mode via `pydantic-evals`, enforce the `52/58` match ratio with all `P_STEP` cases becoming criteria and zero `OWNER` cases answered, write `roadmap_eval/resolve/gold_score.json` in the data directory with its provenance, and fit threshold cuts for each gold-set class of `resolve.question_class` to the cuts path of the point.

#### Scenario: Replay score and fit cuts
- **WHEN** the scorer runs with `--replay`, a temporary data directory, and a temporary cuts path
- **THEN** it writes `gold_score.json`, enforces the bar on passing vs failing reply sets, calls no model, and writes a `Thresholds` file holding one cut for each gold-set class that `resolve.question_class` loads

## ADDED Requirements

### Requirement: The gold-set command runs the live answerer by default
Without `--replay`, `devops roadmap eval resolve` SHALL call the live answerer of the task `refine` for each gold case at the `base_commit` of the case, with the title and body of the item of the case, and SHALL stop at the spend limit `roadmap.resolve.run_cap_usd` and print the spend. With `--replay` it SHALL call no model.

#### Scenario: A wrong live answer lowers the score
- **WHEN** a test runs `devops roadmap eval resolve` without `--replay` with an injected answerer that returns a wrong answer for one of the 58 answer cases
- **THEN** the score has 57 matched answers of 58 rather than 58, and the run fails the bar

#### Scenario: Each answer case runs at its base commit with its item
- **WHEN** a test runs `devops roadmap eval resolve` without `--replay` with an injected answerer
- **THEN** the answerer receives a call for each of the 58 answer cases, and each call carries the `base_commit` of the case and the title and body of the item of the case

#### Scenario: The spend limit stops the live run
- **WHEN** a test runs the command without `--replay` with an injected answerer whose reported spend reaches `roadmap.resolve.run_cap_usd`
- **THEN** the command stops before the next case, prints the spend, and reports the stop

### Requirement: Gold score provenance
The score that `devops roadmap eval resolve` writes SHALL record the mode (`live` or `replay`), the model of the answer run, the version of the tool, the time of the run and the spend. A `replay` score SHALL record no model.

#### Scenario: A replay score is marked replay
- **WHEN** a test runs `devops roadmap eval resolve --replay` and reads the written score
- **THEN** the score has mode `replay`, no model, a version, a time and a spend of 0.0

#### Scenario: A live score is marked live
- **WHEN** a test runs `devops roadmap eval resolve` without `--replay` with an injected answerer and reads the written score
- **THEN** the score has mode `live`, the model of the answer run, the version of the tool, the time of the run and the spend of the run

### Requirement: Plan-mode publish prints each question
The publish phase in mode `plan` SHALL carry the questions and the answers of each item into the published plan, so `render_resolve_plan` prints each question with its class, result, answer and sources of the item.

#### Scenario: Plan mode prints an answered item
- **WHEN** a test calls `publish_resolve` in mode `plan` with an item whose answer run kept an answer and renders the plan of its repository
- **THEN** the text holds the question, its class, its result, its answer and the ref of its source, and the store of the run holds no new write

#### Scenario: Plan mode prints the questions of a stopped answer run
- **WHEN** a test calls `publish_resolve` in mode `plan` with an item whose answer run stopped
- **THEN** the text holds each question of the item with its class and source, and the item names the stop
