# pre-push-branch-current Specification

## Purpose
Keep each push to GitHub on a branch that holds the latest `origin/main`, so that its pull request merges with no conflict and needs no catch-up update.

## Requirements

### Requirement: The pre-push hook refuses a branch that does not hold origin/main

On a `git push` of a branch, the hook `branch-current` SHALL fetch `main` of `origin` with a 24
second limit and SHALL refuse the push when the pushed commit does not hold the fetched commit,
with a message that names `git fetch origin && git rebase origin/main`. A fetch that fails SHALL
refuse the push with its own message. A push of a tag and a run of the stage that is no `git push`
SHALL pass.

#### Scenario: A branch behind main

- **WHEN** `main` of `origin` gains a commit that the pushed branch lacks
- **THEN** the hook exits 1 and names `git fetch origin && git rebase origin/main`

#### Scenario: A rebased branch

- **WHEN** the author rebases the branch onto `origin/main` and pushes again
- **THEN** the hook exits 0

#### Scenario: No push of a branch

- **WHEN** the push is of a tag, or `PRE_COMMIT_REMOTE_BRANCH` is not set
- **THEN** the hook exits 0

### Requirement: A fetch timeout names its limit

When the fetch exits with status 124, the hook SHALL say that it stopped the fetch after 24 seconds
and SHALL NOT say that origin is unavailable. When the fetch exits with another status, the hook
SHALL say that origin is unavailable. The sum of the time limits of the pre-push hooks and the 25
seconds of the rest of the push SHALL stay below the 120 second limit of the agent shell.

#### Scenario: The fetch runs out of time

- **WHEN** the fetch exits with status 124
- **THEN** the hook prints a message that names 24 seconds and exits 1, and the message does not
  say that origin is unavailable

#### Scenario: The fetch fails

- **WHEN** the fetch exits with status 128
- **THEN** the hook prints the unavailable-origin message and exits 1

#### Scenario: The time limits add up

- **WHEN** the time limits of the pre-push hooks are summed with the 25 seconds of the rest of
  the push
- **THEN** the total is less than 120 seconds

### Requirement: The hook tests the pushed commit, else the pushed ref, else HEAD

The hook `branch-current` SHALL test the pushed commit that pre-commit sets in `PRE_COMMIT_TO_REF`, else the pushed ref in `PRE_COMMIT_LOCAL_BRANCH`, else `HEAD`. For the first push of a whole history to a remote that holds no ref, pre-commit sets no pushed commit. The hook SHALL NOT take `HEAD` for the pushed ref then.

#### Scenario: A first push of a ref behind main from a current head

- **WHEN** pre-commit sets only `PRE_COMMIT_LOCAL_BRANCH`, the pushed ref lacks the latest `origin/main`, and `HEAD` holds it
- **THEN** the hook exits 1 and names `git fetch origin && git rebase origin/main`

#### Scenario: A first push of a current ref from a head behind main

- **WHEN** pre-commit sets only `PRE_COMMIT_LOCAL_BRANCH`, the pushed ref holds the latest `origin/main`, and `HEAD` lacks it
- **THEN** the hook exits 0

#### Scenario: The pushed commit outranks the pushed ref

- **WHEN** pre-commit sets both `PRE_COMMIT_TO_REF` and `PRE_COMMIT_LOCAL_BRANCH`, and only the pushed commit holds the latest `origin/main`
- **THEN** the hook exits 0

#### Scenario: No pushed commit and no pushed ref

- **WHEN** pre-commit sets neither variable and `HEAD` lacks the latest `origin/main`
- **THEN** the hook exits 1 and names `git fetch origin && git rebase origin/main`
