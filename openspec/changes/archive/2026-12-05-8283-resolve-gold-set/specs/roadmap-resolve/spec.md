## ADDED Requirements

### Requirement: Gold set fixture and base-commit source verification
The repository SHALL hold the resolve gold set at `tests/fixtures/roadmap_eval/resolve/gold_answers.json` recording `rules_date` `"2026-12-03"`, zero `evidence` keys on any case, valid classes from `{K_TOOL, K_REC, K_DOC, K_BP, P_STEP, OWNER}`, case counts matching the gate constants in `src/devops_cli/config/constants.py`, and a repository `source` path holding each answer case's exact `quote` at `base_commit`.

#### Scenario: Load gold set and check base-commit quotes
- **WHEN** tests load the gold set via `load_gold_set` and run `verify_gold_sources`
- **THEN** all cases pass schema and class validation, `rules_date` equals `"2026-12-03"`, no `evidence` key is present, all quotes exist at `base_commit`, and missing quotes are reported as failures

### Requirement: Spend approvals classify as OWNER
`classify_question` SHALL classify approvals of spend, paid runs, or cost rises as `OWNER` under `spend caps`.

#### Scenario: Four spend approval texts
- **WHEN** `classify_question` runs on the spend-approval questions of `#3566`, `#3239`, `#3066`, and `#3291`
- **THEN** each call returns `QuestionClass.OWNER`

### Requirement: Plan-mode gold-set scorer and fitted cuts command
`devops roadmap eval resolve` SHALL run the resolve answer step in plan mode via `pydantic-evals`, enforce the `52/58` match ratio with all `P_STEP` cases becoming criteria and zero `OWNER` cases answered, write `roadmap_eval/resolve/gold_score.json` in the data directory, and fit threshold cuts for each gold-set class of `resolve.question_class` to the cuts path of the point.

#### Scenario: Replay score and fit cuts
- **WHEN** the scorer runs with recorded replies, a temporary data directory, and a temporary cuts path
- **THEN** it writes `gold_score.json`, enforces the bar on passing vs failing reply sets, and writes a `Thresholds` file holding one cut for each gold-set class that `resolve.question_class` loads

### Requirement: Shadow mode keeps resolve answers unchanged
Running `resolve.question_class` in `shadow` mode SHALL record a decision band for each evaluated question without altering `ItemAnswers.entries` or `ItemAnswers.frame`.

#### Scenario: Off and shadow agree on answers
- **WHEN** `answer_item` runs on the same questions with `resolve.question_class` `off` vs `shadow`
- **THEN** the two runs produce equal `entries` and `frame`, and `shadow` records one band decision per evaluated question
