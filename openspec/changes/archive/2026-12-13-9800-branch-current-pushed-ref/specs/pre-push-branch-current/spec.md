## ADDED Requirements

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
