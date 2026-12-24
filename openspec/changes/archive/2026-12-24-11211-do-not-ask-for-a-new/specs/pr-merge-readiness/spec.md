# Spec Delta

## ADDED Requirements

### Requirement: pr ready exits 8 while a check of an already ready pull request runs
`devops pr ready` SHALL read the checks of the head of a pull request that is already ready before it reads the code scanning blockers. While a check of the head has the bucket `pending`, the command SHALL name the running check, SHALL exit 8 and SHALL print no code scanning blocker, also when another check of the head failed. A head that reports no check SHALL keep the code scanning answer: exit 1 with each code scanning blocker, else exit 0.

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
For a merged pull request that is not a draft, `devops pr ready` SHALL read no check of the head and SHALL exit 0.

#### Scenario: The ready command on a merged pull request with a running check
- **WHEN** the pull request is merged, `gh pr checks` reports a check with the bucket `pending`, and a test calls `devops pr ready <n>`
- **THEN** the command exits 0 and names no running check

### Requirement: The verdict gives the exit codes of the monitor and of pr ready on a draft
`devops pr monitor` SHALL judge a pull request through the merge-readiness verdict. For a draft, `devops pr ready` SHALL ask `draft_readiness` first and then read the verdict, and the first answer SHALL end the command: exit 1 for a refusal, such as a failed or an unread check, exit 8 while a check runs, then exit 1 for the blockers of the verdict. When the only blocker is a mergeability that GitHub still computes, it SHALL exit 8. The GitHub state `blocked` SHALL only be a warning.

#### Scenario: The exit codes
- **WHEN** the pull request is ready, has a running check, a failed check, unread checks, an unresolved review thread, or is a draft, and `pr ready` reads it as a draft
- **THEN** `pr ready` exits 0, 8, 1, 1, 1 and 0, and `pr monitor` exits 0, 3, 1, 1, 2 and 2

#### Scenario: GitHub still computes the mergeability of a draft
- **WHEN** a draft has passing checks, GitHub gives `mergeable: null` and `mergeable_state: unknown`, and nothing else blocks
- **THEN** `pr ready` says that the mergeability is not known yet, exits 8, and the pull request stays a draft

#### Scenario: A missing priority label stops pr ready
- **WHEN** a draft pull request with passing checks closes an issue that holds no `priority/*` label
- **THEN** `pr ready` names the blocker, exits 1, and the pull request stays a draft

### Requirement: An unfinished step before the merge blocks the merge and pr ready

`devops pr check-readiness` SHALL add one `BlockerKind.PRE_MERGE` blocker for each change folder of the pull request whose `tasks.md` holds an unfinished step in a section whose heading names a step before the merge, and the blocker SHALL name each such step. A plan pull request SHALL get none. For a draft with no earlier answer, such as a running check, `devops pr ready` SHALL name each such blocker, exit 1 and keep the draft, and `devops pr monitor` SHALL exit 2 with it.

#### Scenario: An unticked task before the merge

- **WHEN** `devops pr check-readiness` judges a pull request whose change holds the section `## Agent step before the merge` with the unticked task `- [ ] Run the live move`, and nothing else blocks
- **THEN** the verdict holds one `BlockerKind.PRE_MERGE` blocker whose text holds `Run the live move`, and `is_ready` is false

#### Scenario: Two change folders

- **WHEN** the pull request changes one change folder whose `tasks.md` holds the unfinished step `Run the live move` before the merge and another change folder whose `tasks.md` holds no unfinished step
- **THEN** the verdict holds one `BlockerKind.PRE_MERGE` blocker, whose text holds `Run the live move` and no step of the second change folder

#### Scenario: A change with no such heading

- **WHEN** the `tasks.md` of the change holds no heading that names a step before the merge, and one task of another section is unticked
- **THEN** the verdict holds no `BlockerKind.PRE_MERGE` blocker

#### Scenario: A plan pull request

- **WHEN** `devops pr check-readiness` judges a pull request whose title is `docs(spec): plan #8585 hold a merge until its pre-merge step runs` and whose change holds an unfinished step before the merge
- **THEN** the verdict holds no `BlockerKind.PRE_MERGE` blocker

#### Scenario: pr ready names the step and keeps the draft

- **WHEN** `devops pr ready` runs on a draft that is not the delivery of an implement Job, whose change holds an unfinished step before the merge, with passing checks
- **THEN** the command names the step, exits 1, and the pull request stays a draft

#### Scenario: The monitor exits 2

- **WHEN** `devops pr monitor` reads a pull request whose change holds an unfinished step before the merge, with no check running and no other blocker
- **THEN** the monitor exits 2 and names the step

## REMOVED Requirements

### Requirement: The monitor and pr ready map the verdict to their exit codes
**Reason**: It holds for a draft alone, and it says that a blocker is a warning that keeps exit 0. `devops pr ready` refuses each blocker except the GitHub state `blocked` since #10395.
**Migration**: None. The requirement "The verdict gives the exit codes of the monitor and of pr ready on a draft" replaces it.

### Requirement: The verdict names each unfinished step before the merge
**Reason**: It says that `devops pr ready` prints the step as a warning and marks the pull request ready. The command names the step, exits 1 and keeps the draft since #10395.
**Migration**: None. The requirement "An unfinished step before the merge blocks the merge and pr ready" replaces it and keeps the other rules and scenarios.

## MODIFIED Requirements

### Requirement: pr ready names an absent code scanning result
When no earlier answer ends the command, such as a running check or a check read that fails, `devops pr ready` SHALL name each required code scanning tool that has no result on the head as a blocker, SHALL exit 1 and SHALL NOT mark a draft ready. The rule is the same for a pull request that is already ready.

#### Scenario: The ready command on a draft with no result of a required code scanning tool
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, each check of the head passed, the pull request is a draft, and a test calls `devops pr ready <n>`
- **THEN** the output names the absent result of CodeQL as a blocker and gives the same fix as the monitor, and the pull request stays a draft

#### Scenario: The ready command on a pull request that is already ready
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, no check of the head has the bucket `pending`, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output names the absent result of CodeQL as a blocker and the command exits 1

### Requirement: pr ready waits for checks that the base branch requires

When gh answers `no checks reported` and the rules of the base branch hold a
`required_status_checks` rule, the verdict SHALL keep the pending stand-in, and `devops pr ready`
of a draft SHALL exit 8 and mark nothing. A read of the rules that fails SHALL keep the pending stand-in too.

#### Scenario: Required checks that have not started

- **WHEN** the pull request is a draft, gh answers `no checks reported` and the rules of `main` require the check CI
- **THEN** `pr ready` exits 8 and marks nothing

#### Scenario: The rules cannot be read

- **WHEN** the pull request is a draft, gh answers `no checks reported` and GitHub answers the read of the rules of `main`
  with HTTP 403
- **THEN** `pr ready` exits 8 and marks nothing

### Requirement: pr ready does not wait for checks in a repository with no CI

When gh answers `no checks reported` for the pull request, and the rules of its base branch hold
no `required_status_checks` rule, the merge readiness verdict SHALL add no pending-check blocker
and SHALL name the missing CI in an INFO advisory. GitHub merges such a pull request with no
check. For a draft, `devops pr ready` SHALL say so, SHALL NOT judge the checks or warn of them, and SHALL mark
the pull request ready with no `--force` when nothing else blocks.

#### Scenario: A repository with no CI

- **WHEN** the pull request is a draft with no other blocker, gh answers `no checks reported` and the rules of `main` hold no
  `required_status_checks` rule
- **THEN** `pr ready` names the repository, says that the rules of `main` require no check,
  marks the pull request ready, and exits 0 with no warning about "no checks reported"

#### Scenario: A push-only workflow

- **WHEN** the pull request is a draft with no other blocker, the only workflow of the repository has `push` and `workflow_dispatch` triggers, so gh
  answers `no checks reported`, and the rules of `main` require no check
- **THEN** `pr ready` marks the pull request ready and exits 0

#### Scenario: A path filter that skips every changed file

- **WHEN** the pull request is a draft with no other blocker, the `paths` filter of the `pull_request` workflow skips every changed file, so gh
  answers `no checks reported`, and the rules of `main` require no check
- **THEN** `pr ready` marks the pull request ready and exits 0

### Requirement: pr ready asks the readiness function
`devops pr ready` SHALL ask `draft_readiness` for a draft, with the word of the author given, unless `--undo` is passed. It SHALL exit 1 for a refusal and give the count of the unticked tasks of an implement pull request, and SHALL exit 8 for a wait. A read of the item that fails SHALL stop the command with exit 1 and the error. `devops pr ready` SHALL pass undeclared `gh` arguments through and SHALL exit 2 with no `gh` call when given `-m`, `--monitor`, or `-f`.

#### Scenario: A partial implement pull request
- **WHEN** a person runs `devops pr ready` for a draft whose item holds `implement.pr` of it and whose `tasks.md` has an unticked task
- **THEN** the command exits 1, prints the count, and marks nothing

#### Scenario: The exit codes of the checks stay
- **WHEN** the draft has a running check, a failed check, or unread checks
- **THEN** the command exits 8, 1 and 1

#### Scenario: A branch with no item
- **WHEN** the head branch names no issue, the checks pass and nothing else blocks
- **THEN** the command marks the pull request ready as before

#### Scenario: The record cannot be read
- **WHEN** GitHub refuses the read of the item that the head branch names
- **THEN** the command exits 1 with the error and marks nothing

#### Scenario: Undo marks a pull request as draft without checking readiness
- **WHEN** a person runs `devops pr ready 42 --undo`
- **THEN** `pr ready` sends `gh pr ready 42 --undo` through `mark_draft` without calling `draft_readiness`

### Requirement: Readiness refuses a Refs footer line

`devops pr check-readiness` SHALL add one `BlockerKind.GROUNDING` blocker for each line of the final paragraph of the body of a plan or a delivery pull request that `refs_footer_problems` names, and the exit status SHALL be 1. For a draft with no earlier answer, such as a running check, `devops pr ready` SHALL name each such blocker, exit 1 and keep the draft, and `devops pr monitor` SHALL exit 2 with it.

#### Scenario: A delivery whose body ends with a Refs footer

- **WHEN** `devops pr check-readiness` judges a pull request whose body ends with the line `Refs #123`, and nothing else blocks it
- **THEN** the exit status is 1, and the output holds the line `Refs #123` and the closing reference that release-please writes from it

#### Scenario: A Refs line in an earlier paragraph

- **WHEN** the body of the pull request holds the line `Refs #123` in a paragraph above its final paragraph, and nothing else blocks it
- **THEN** the exit status is 0 and the output holds the success line of the pull request

#### Scenario: A plan whose body ends with a Refs footer

- **WHEN** the title of the pull request is a plan title and the final paragraph of its body holds the line `Refs #123`
- **THEN** the verdict holds one blocker that names `Refs #123`
