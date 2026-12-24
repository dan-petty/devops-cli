# Spec Delta

## ADDED Requirements

### Requirement: pr ready exits 8 while a check of an already ready pull request runs
`devops pr ready` SHALL read the checks of the head of a pull request that is already ready before it reads the code scanning blockers. While a check of the head has the bucket `pending`, the command SHALL name the running check, SHALL exit 8 and SHALL print no code scanning blocker, also when another check of the head failed. A head that reports no check SHALL keep the code scanning answer and exit 1.

#### Scenario: The ready command on an already ready pull request with a running check and a code scanning rule
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, `gh pr checks` reports the check `Analyze (python)` with the bucket `pending`, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output says `A check runs: Analyze (python).`, the command exits 8, and the output holds neither `no code scanning result` nor `Push a new head`

#### Scenario: The ready command on an already ready pull request with a running check and a failed check
- **WHEN** `gh pr checks` reports the check `Lint` with the bucket `fail` and the check `Analyze (python)` with the bucket `pending`, the rules of the base branch hold a `code_scanning` rule for the tool CodeQL that has no result on the head, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output says `A check runs: Analyze (python).`, the command exits 8, and the output holds no `Push a new head`

#### Scenario: The ready command on an already ready pull request that reports no check
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, `gh pr checks` answers that the head reports no check, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output names the absent result of CodeQL as a blocker, and the command exits 1

### Requirement: pr ready waits for no check of a merged pull request
For a merged pull request, `devops pr ready` SHALL read no check of the head and SHALL exit 0.

#### Scenario: The ready command on a merged pull request with a running check
- **WHEN** the pull request is merged, `gh pr checks` reports a check with the bucket `pending`, and a test calls `devops pr ready <n>`
- **THEN** the command exits 0 and names no running check

## MODIFIED Requirements

### Requirement: pr ready names an absent code scanning result
`devops pr ready` SHALL name each required code scanning tool that has no result on the head as a blocker and SHALL NOT mark the pull request ready. On a pull request that is already ready and whose head has no running check, it SHALL name the same blocker and SHALL exit 1.

#### Scenario: The ready command on a draft with no result of a required code scanning tool
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, the pull request is a draft, and a test calls `devops pr ready <n>`
- **THEN** the output names the absent result of CodeQL as a blocker and gives the same fix as the monitor, and the pull request stays a draft

#### Scenario: The ready command on a pull request that is already ready
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, no check of the head has the bucket `pending`, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output names the absent result of CodeQL as a blocker and the command exits 1
