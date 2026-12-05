# roadmap-attempt-evaluation Specification

## Purpose

Optional post-attempt evaluation step emitting deterministic run facts and decision-model cause answers on `roadmap job evaluation:` lines and reporting cause shares in `devops roadmap eval grades` (#5525).

## ADDED Requirements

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
The run-facts builder SHALL count tool calls by name, repeated reads, repeated searches, tool errors, phase timings/sizes, start context tokens, and open findings, and evaluation log lines SHALL sanitize names to at most 64 `[A-Za-z0-9_.-]` characters (falling back to `other`) while carrying `job`, `repo`, `item`, and `attempt`.

#### Scenario: Evaluation line sanitizes invalid names
- **WHEN** an answer contains spaces or exceeds 64 characters
- **THEN** the emitted `roadmap job evaluation:` line writes `other` for the sanitized name and retains `job`, `repo`, `item`, and `attempt`

### Requirement: Safe fallback and eval grades cause shares
Decision-model failures SHALL leave job results, records, issues, and branches unchanged while recording `outcome=unavailable`, and `devops roadmap eval grades` SHALL report cause shares only for jobs with 5 or more evaluated attempts.

#### Scenario: Five evaluated stage attempts vs four implement attempts
- **WHEN** Loki holds 5 evaluated stage attempts (3 `unclear_issue`, 2 `missing_context`) and 4 evaluated implement attempts
- **THEN** `eval grades` prints stage shares `unclear_issue` `0.6` and `missing_context` `0.4` and prints no cause share for implement
