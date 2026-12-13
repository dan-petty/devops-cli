## MODIFIED Requirements

### Requirement: The git hooks check each commit message
`.pre-commit-config.yaml` SHALL run the upstream hook `commitizen` at `commit-msg` and the local hook `commitizen-branch` at `pre-push` with the limit of 72 characters, and one `pre-commit install` SHALL install both hook types. `commitizen-branch` SHALL check the commits that the pushed ref has and `origin/main` does not.

#### Scenario: A commit with a bad message
- **WHEN** a person runs `uv run pre-commit install` in a clone and then `git commit -m "bad message"`
- **THEN** the hook `commitizen` fails and git makes no commit

#### Scenario: A pushed branch with a bad message
- **WHEN** a commit of the branch past `origin/main` has the message `bad message` and a person pushes the branch
- **THEN** the hook `commitizen-branch` fails and git pushes nothing

#### Scenario: A push after a rebase
- **WHEN** a person rebases a pushed branch onto a `main` whose commits have subjects over 72 characters, and pushes it again
- **THEN** the hook `commitizen-branch` passes

## ADDED Requirements

### Requirement: The branch hook handles a push with no range
When pre-commit sets no `PRE_COMMIT_TO_REF`, as for the first push of a whole history to a remote with no ref, `commitizen-branch` SHALL take `HEAD` as the pushed ref. A range that holds no commit SHALL pass the hook, and every other failure of `cz check`, and a run that ends at the `timeout` limit of the entry, SHALL fail it.

#### Scenario: A first push with no range
- **WHEN** pre-commit sets no `PRE_COMMIT_TO_REF` and `HEAD` adds no commit past `origin/main`
- **THEN** the hook `commitizen-branch` passes

#### Scenario: An unset range with a bad commit
- **WHEN** pre-commit sets no `PRE_COMMIT_TO_REF` and a commit of `HEAD` past `origin/main` has the message `bad message`
- **THEN** the hook `commitizen-branch` fails and names the commit

#### Scenario: A range that git does not know
- **WHEN** `PRE_COMMIT_TO_REF` names a revision that does not exist
- **THEN** the hook `commitizen-branch` fails

#### Scenario: A check that runs past its limit
- **WHEN** `timeout` ends `cz check` with the exit code 124
- **THEN** the hook `commitizen-branch` fails
