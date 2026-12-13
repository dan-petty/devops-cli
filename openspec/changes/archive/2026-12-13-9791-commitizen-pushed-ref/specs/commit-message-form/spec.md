## MODIFIED Requirements

### Requirement: The branch hook handles a push with no range
`commitizen-branch` SHALL check the commits from `origin/main` to the pushed commit that pre-commit sets in `PRE_COMMIT_TO_REF`, else to the pushed ref in `PRE_COMMIT_LOCAL_BRANCH`, else to `HEAD`. A range with no commit SHALL pass the hook, and every other failure of `cz check` SHALL fail it. A run that ends at the `timeout` limit SHALL fail it with one line that names the cause.

#### Scenario: A first push with no range
- **WHEN** pre-commit sets no `PRE_COMMIT_TO_REF` and the pushed ref adds no commit past `origin/main`
- **THEN** the hook `commitizen-branch` passes

#### Scenario: A first push of a ref with a bad commit
- **WHEN** pre-commit sets only `PRE_COMMIT_LOCAL_BRANCH`, a commit of that ref past `origin/main` has the message `bad message`, and `HEAD` holds no such commit
- **THEN** the hook `commitizen-branch` fails and names the commit

#### Scenario: A first push of a clean ref from a bad head
- **WHEN** pre-commit sets only `PRE_COMMIT_LOCAL_BRANCH`, the pushed ref holds only valid commits past `origin/main`, and a commit of `HEAD` past `origin/main` has the message `bad message`
- **THEN** the hook `commitizen-branch` passes

#### Scenario: An unset range with a bad commit
- **WHEN** pre-commit sets neither variable and a commit of `HEAD` past `origin/main` has the message `bad message`
- **THEN** the hook `commitizen-branch` fails and names the commit

#### Scenario: A range that git does not know
- **WHEN** `PRE_COMMIT_TO_REF` names a revision that does not exist
- **THEN** the hook `commitizen-branch` fails

#### Scenario: A check that runs past its limit
- **WHEN** `timeout` ends `cz check` with the exit code 124
- **THEN** the hook `commitizen-branch` fails and prints one line that names the cause
