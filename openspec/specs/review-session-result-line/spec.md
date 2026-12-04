# review-session-result-line Specification

## Purpose

The job result line of a review session. Each session of `devops review` on a pull request, a branch or a path writes one `code_review` line, so `devops roadmap eval grades` can grade the session and show its cost. The precision of the findings stays in `devops review stats`.

## Requirements

### Requirement: Review session result line
Each review session SHALL write one job result line with `job="code_review"`. The session of `--summary` and a dry run SHALL write no line.

#### Scenario: A completed session writes one line
- **WHEN** a test review session runs with a fake model over one file and writes its report
- **THEN** the line has `job=code_review`, `result=completed`, `success=true`, `first_pass=true`, `files=1` and `findings=0`, with the attempt counts of the session

#### Scenario: A summary writes no line
- **WHEN** a test runs a review with `summary_only` true
- **THEN** the log holds no `code_review` line

### Requirement: Partial result on a failed file
A review session SHALL write `result="partial"` when a file fails and the report is still written. The class of the line SHALL be the failure class of the error of the first failed file.

#### Scenario: A failed file unit records partial
- **WHEN** a test review session has one file whose payload fails with an `AIClientError` and the session writes its report
- **THEN** the line has `result=partial`, `success=false`, `first_pass=false` and `class=provider`

### Requirement: Failed result with no report
A review session SHALL write `result="failed"` when it raises before its report is written, and SHALL raise the error again.

#### Scenario: A session that raises before its report records failed
- **WHEN** a test review session raises an `AIClientError` before it writes its report
- **THEN** the line has `result=failed`, `success=false` and `class=provider`, and the error reaches the caller

### Requirement: First pass from retry and fallback counts
The `code_review` result line SHALL set `first_pass=false` when `chunk_retries` or `fallbacks` is not zero.

#### Scenario: One chunk retry clears first pass
- **WHEN** a test logs a `code_review` line with `result=completed` and `chunk_retries=1`
- **THEN** the line has `success=true` and `first_pass=false`

### Requirement: Review counts and attempt counts
The `code_review` result line SHALL carry `files` and `findings` of the session and the attempt counts `model_calls`, `tokens`, `seconds`, `cost_usd_micros` and `gh_requests`.

#### Scenario: Counts come from the session
- **WHEN** a test review session reviews two files
- **THEN** the line has `files=2` and the five attempt counts

### Requirement: Target repository and item
The `code_review` result line SHALL set `repo` to the target repository and `item` to the pull request number, or `none` for a branch or path target.

#### Scenario: A pull request target records its item
- **WHEN** a test review session targets pull request 123 of `owner/repo`
- **THEN** the line has `repo=owner/repo` and `item=#123`

### Requirement: Grade report lists code_review
The grade report SHALL list `code_review` when a result line for the job `code_review` exists.

#### Scenario: The grades report lists code_review
- **WHEN** a test builds the grade report with one `code_review` attempt
- **THEN** the report holds one row for `code_review`
