# jev-job-result-line Specification

## Purpose

Records one `roadmap job result:` log line for every Jev model request from `ResolverChain` or `ask_jev` so Loki metrics and `devops roadmap eval grades` track `jev` reliability without exposing question or free-form answer text.

## Requirements

### Requirement: Jev result line for a decision point
`ResolverChain` SHALL log one `jev` result line (`job=jev`, `repo=none`, `point=<point>`, `item=#<n>` or `none`, `retries=0`) for each Jev request: `result=decided` with `first_pass=true` and `answer=<band>` on success, or `result=failed_open` with `answer=none` and `FailureClass` (`timeout`, `provider`, `parser`, or `ci_infra`) on failure before falling back.

#### Scenario: Decided and failed-open decision point requests
- **WHEN** `ResolverChain.decide` runs with a valid model answer, a `TimeoutError`, a `ModelAPIError`, or a missing-answer response
- **THEN** it logs `result=decided` with `answer=<band>` on success or `result=failed_open` with `class=timeout`, `class=provider` (`infra=true`), or `class=parser` accordingly

### Requirement: Ask-jev result line with no free text
`ask_jev` SHALL log one `jev` result line per request (`point=ask-jev`, `item=none`, `repo=none`) carrying the closed option/score label as `answer` and excluding question, option description, or free-form answer text.

#### Scenario: Ask-jev choice writes option label without question text
- **WHEN** `ask_jev` completes or fails a model request for a question
- **THEN** the captured result line omits question text and records the closed option label (or `none` on failure)

### Requirement: Grade report includes Jev job
`devops roadmap eval grades` SHALL include a row for `jev` scored from its result lines using `SUCCESS_RESULTS` and the `first_pass` field of lines for jobs in `FIRST_PASS`.

#### Scenario: Grade report includes Jev row
- **WHEN** `build_grade_report` renders from Loki data containing a `jev` result line
- **THEN** the report includes a `jev` workflow row
