# Spec Delta

## ADDED Requirements

### Requirement: pr ready exits 8 while a check of an already ready pull request runs
`devops pr ready` SHALL read the checks of the head of a pull request that is already ready before it reads the code scanning blockers. While a check of the head has the bucket `pending`, the command SHALL name the running check, SHALL exit 8, and SHALL print no code scanning blocker and no instruction to push a new head. A head that reports no check SHALL keep the code scanning answer and exit 1.

#### Scenario: The ready command on an already ready pull request with a running check and a code scanning rule
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, `gh pr checks` reports the check `Analyze (python)` with the bucket `pending`, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output says `A check runs: Analyze (python).`, the command exits 8, and the output holds neither `no code scanning result` nor `Push a new head`

#### Scenario: The ready command on an already ready pull request that reports no check
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, `gh pr checks` answers that the head reports no check, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output names the absent result of CodeQL as a blocker, and the command exits 1
