## ADDED Requirements

### Requirement: The roadmap step watch reads once
`devops roadmap step watch` SHALL read the pull request and its check runs one time and print one verdict as one JSON line. It SHALL NOT wait, and it SHALL NOT read the pull request again. A failed read SHALL stop the step with exit code 1. The step SHALL take only the options `--repo`, `--pull`, `--head` and `--dry-run`.

#### Scenario: A check still runs
- **WHEN** the step reads a pull request whose check run has the status `in_progress`
- **THEN** the step gives the verdict PENDING after one read of the pull request, with no wait

#### Scenario: The read fails
- **WHEN** GitHub has no pull request with the number that the step reads
- **THEN** the step prints "Could not watch PR #<n>" and exits with code 1, after one read and no wait

#### Scenario: A poll option
- **WHEN** a call of the step gives `--interval`
- **THEN** the step stops with a usage error and exit code 2
