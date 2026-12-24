# Spec Delta

## ADDED Requirements

### Requirement: pr ready exits 8 while a check of an already ready pull request runs
`devops pr ready` SHALL read the checks of the head of a pull request that is already ready before it reads the code scanning blockers. While a check of the head has the bucket `pending`, the command SHALL name the running check, SHALL exit 8 and SHALL print no code scanning blocker, also when another check of the head failed. A head that reports no check SHALL keep the code scanning answer: exit 1 when a required tool has no result, else exit 0.

#### Scenario: The ready command on an already ready pull request with a running check and a code scanning rule
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, `gh pr checks` reports the check `Analyze (python)` with the bucket `pending`, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output says `A check runs: Analyze (python).`, the command exits 8, and the output holds neither `no code scanning result` nor `Push a new head`

#### Scenario: The ready command on an already ready pull request with a running check and a failed check
- **WHEN** `gh pr checks` reports the check `Lint` with the bucket `fail` and the check `Analyze (python)` with the bucket `pending`, the rules of the base branch hold a `code_scanning` rule for the tool CodeQL that has no result on the head, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output says `A check runs: Analyze (python).`, the command exits 8, and the output holds no `Push a new head`

#### Scenario: The ready command on an already ready pull request that reports no check
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, `gh pr checks` answers that the head reports no check, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output names the absent result of CodeQL as a blocker, and the command exits 1

### Requirement: pr ready names a failed check read of an already ready pull request
When the read of the checks of an already ready pull request fails, `devops pr ready` SHALL name the reason of the failed read, SHALL exit 1 and SHALL print no code scanning blocker.

#### Scenario: The ready command on an already ready pull request whose checks cannot be read
- **WHEN** `gh pr checks` fails with `HTTP 502: Bad Gateway`, the rules of the base branch hold a `code_scanning` rule for the tool CodeQL that has no result on the head, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output holds `HTTP 502: Bad Gateway`, the command exits 1, and the output holds no `Push a new head`

### Requirement: pr ready waits for no check of a merged pull request
For a merged pull request, `devops pr ready` SHALL read no check of the head and SHALL exit 0.

#### Scenario: The ready command on a merged pull request with a running check
- **WHEN** the pull request is merged, `gh pr checks` reports a check with the bucket `pending`, and a test calls `devops pr ready <n>`
- **THEN** the command exits 0 and names no running check

## MODIFIED Requirements

### Requirement: The monitor and pr ready map the verdict to their exit codes
`devops pr monitor` SHALL judge a pull request through the merge-readiness verdict, and `devops pr ready` SHALL judge a draft through it. For a draft, `devops pr ready` SHALL exit 1 when a check failed or could not be read and 8 while a check runs, and SHALL print each other blocker as a warning and mark the pull request ready.

#### Scenario: The exit codes
- **WHEN** the pull request is ready, has a running check, a failed check, unread checks, an unresolved review thread, or is a draft, and `pr ready` reads it as a draft
- **THEN** `pr ready` exits 0, 8, 1, 1, 0 and 0, and `pr monitor` exits 0, 3, 1, 1, 2 and 2

#### Scenario: A missing priority label does not stop pr ready
- **WHEN** a draft pull request with passing checks closes an issue that holds no `priority/*` label
- **THEN** `pr ready` prints the blocker as a warning, marks the pull request ready, and exits 0

### Requirement: pr ready names an absent code scanning result
`devops pr ready` SHALL name each required code scanning tool that has no result on the head as a blocker and SHALL NOT mark the pull request ready. On a pull request that is already ready and whose head has no running check, it SHALL name the same blocker and SHALL exit 1.

#### Scenario: The ready command on a draft with no result of a required code scanning tool
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, the pull request is a draft, and a test calls `devops pr ready <n>`
- **THEN** the output names the absent result of CodeQL as a blocker and gives the same fix as the monitor, and the pull request stays a draft

#### Scenario: The ready command on a pull request that is already ready
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, no check of the head has the bucket `pending`, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output names the absent result of CodeQL as a blocker and the command exits 1
