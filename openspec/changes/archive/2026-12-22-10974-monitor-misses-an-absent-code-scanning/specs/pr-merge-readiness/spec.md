## ADDED Requirements

### Requirement: The verdict names a required code scanning tool with no result on the head
When the rules of the base branch hold a `code_scanning` rule, the merge-readiness verdict SHALL read the check runs of the head and SHALL add one blocker for each tool of `code_scanning_tools` that holds no check run of the app `github-advanced-security` on the head. Each blocker SHALL name the tool and SHALL give the fix: push a new head, with an empty commit or an amended commit, to start the run.

#### Scenario: A required tool with no result on the head
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, and a test calls `devops pr monitor <n>`
- **THEN** the output names the absent result of CodeQL as a blocker and says to push a new head, with an empty commit or an amended commit, to start the run

#### Scenario: check-readiness names the same blocker
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, and a test calls `devops pr check-readiness <n>`
- **THEN** the output names the absent result of CodeQL as a blocker and the command exits 1

#### Scenario: A head with a result of the tool
- **WHEN** the check runs of the head hold a `CodeQL` check run of the app `github-advanced-security`
- **THEN** the verdict adds no code scanning blocker

#### Scenario: A result check that has not passed
- **WHEN** the check runs of the head hold a `CodeQL` check run of the app `github-advanced-security` with the conclusion `failure`
- **THEN** the verdict adds no code scanning blocker, and the check verdict names the failed check

#### Scenario: The rules hold no code scanning rule
- **WHEN** the rules of the base branch hold no `code_scanning` rule
- **THEN** the verdict reads no check run for code scanning and adds no code scanning blocker

### Requirement: A failed read of the head check runs blocks the verdict
A read of the check runs of the head that fails SHALL add a blocker that names the failed read and SHALL add no blocker that names a tool. The monitor SHALL exit 1 for that blocker, as it does for a check read that fails.

#### Scenario: The read of the head check runs fails
- **WHEN** the rules of the base branch hold a `code_scanning` rule and the read of the check runs of the head fails
- **THEN** the verdict adds a blocker that names the failed read, no blocker names a tool, and `devops pr monitor <n>` exits 1

### Requirement: The code scanning judge names no tool when the rules cannot be read
A read of the rules of the base branch that fails SHALL add no code scanning blocker, since the failed read names no tool. The check and review paths SHALL keep their own blockers that fail closed.

#### Scenario: The read of the rules fails
- **WHEN** the read of the rules of the base branch fails and the head holds no check of a code scanning tool
- **THEN** the verdict adds no code scanning blocker and reads no check run for code scanning

### Requirement: pr ready names an absent code scanning result
`devops pr ready` SHALL name each required code scanning tool that has no result on the head as a blocker and SHALL NOT mark the pull request ready. On a pull request that is already ready, it SHALL name the same blocker and SHALL exit 1.

#### Scenario: The ready command on a draft with no result of a required code scanning tool
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, the pull request is a draft, and a test calls `devops pr ready <n>`
- **THEN** the output names the absent result of CodeQL as a blocker and gives the same fix as the monitor, and the pull request stays a draft

#### Scenario: The ready command on a pull request that is already ready
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output names the absent result of CodeQL as a blocker and the command exits 1
