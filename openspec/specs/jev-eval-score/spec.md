# jev-eval-score Specification

## Purpose

Persists completed `devops roadmap eval jev` comparison scores under `.data/` and displays the latest score beside the `jev` grade in `devops roadmap eval grades`.

## Requirements

### Requirement: Single Jev eval score
`jev_eval` SHALL compute the Jev comparison score in `[0, 1]` as the mean of duplicate agreement ratio and the mean four-field label agreement ratio.

#### Scenario: Mean of two ratios
- **WHEN** `mean_jev_score` is called with duplicate agreement `1.0` and label agreement `0.5`
- **THEN** The returned score is `0.75`

### Requirement: Append-only JSON Lines score store
`devops roadmap eval jev` SHALL append one JSON Lines record (`date`, `model`, `score`) with `model=CONST_AI_JEV_MODEL` under `.data/` on every completed comparison run without overwriting earlier records. On `OSError` writing the record, the command SHALL print the comparison, print an error, and exit `1`.

#### Scenario: Two runs keep two records
- **WHEN** `devops roadmap eval jev` completes twice under the same `.data/` directory
- **THEN** `jev_eval_scores.jsonl` contains two valid JSON Lines records in run order

#### Scenario: Failed write exits 1 after printing comparison
- **WHEN** Writing the score record raises `OSError` after the comparison completes
- **THEN** The command prints the comparison and error message and exits `1`

### Requirement: Jev score column in grades report
`devops roadmap eval grades` SHALL show the last stored score with two decimal places in the `jev` `Score` column beside `Grade` when present, and `none` when no record is stored.

#### Scenario: Stored score vs empty store
- **WHEN** The store holds no record, `jev` shows `none` in the `Score` column; when two records are stored, `jev` shows the second score formatted to two decimal places
- **THEN** Both rendered tables show the expected `Score` cell beside `Grade`
