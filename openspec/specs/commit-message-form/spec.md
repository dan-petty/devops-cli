# commit-message-form Specification

## Purpose

The one form of a commit message and of a pull request title in this repository, checked by commitizen at the git hooks and in CI.

## Requirements

### Requirement: commitizen holds the form of a message
`[tool.commitizen]` of `pyproject.toml` SHALL name `cz_conventional_commits` with its default types and no scope list. A first line SHALL have at most 72 characters. A `!` and a `BREAKING CHANGE` footer SHALL be allowed. commitizen SHALL only check messages: release-please makes the releases.

#### Scenario: A message in the form
- **WHEN** a person runs `uv run cz check --message-length-limit 72 --message "feat(any-scope)!: build it"`
- **THEN** the command exits 0

#### Scenario: A first line over the limit
- **WHEN** a person runs the same command with a first line of 73 characters
- **THEN** the command exits non-zero and names the limit 72

#### Scenario: A message with no type
- **WHEN** a person runs the same command with `--message "A plain title"`
- **THEN** the command exits non-zero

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

### Requirement: CI checks the pull request title with the same configuration
The job `Semantic PR title` of `.github/workflows/pr-checks.yml` SHALL run `cz check` on the title of each pull request into `main` with the limit of 72 characters and no allowed prefix, and SHALL give the title to the shell only through a variable of the environment. The job SHALL refuse a type that ships no release when the pull request changes runtime code. It SHALL run in the devtools image that `.devcontainer/Dockerfile` pins, and SHALL install no package but those of `package-lock.json`.

#### Scenario: The workflow passes its checks
- **WHEN** a person runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** the two checks pass

#### Scenario: The programs come from the image
- **WHEN** a pull request into `main` starts the job
- **THEN** the job has no `actions/setup-node` step, no `setup-toolchain` step and no `uv` command, and the check `Semantic PR title` passes for a correct title

#### Scenario: A type that release-please does not list
- **WHEN** the release check reads the title `bump(cli): raise it` and a changed file under `src/devops_cli/`
- **THEN** it refuses the title

#### Scenario: A title that release-please drops
- **WHEN** a pull request into `main` has the title `Revert "feat: a change"`
- **THEN** the check `Semantic PR title` fails, as a live run on the pull request shows

### Requirement: A generated first line fits the form
A title or a commit message that the code of this repository generates SHALL be a Conventional Commit with a first line of at most 72 characters, and no summary SHALL be cut. A delivery title over the limit SHALL lose its scope. A commit message of a job with a longer first line SHALL get a short first line and keep the whole message as its body.

#### Scenario: A long type and scope
- **WHEN** a delivery title is built for an issue title with the head `refactor(devcontainer):` and a summary of 60 characters
- **THEN** the title has the head `refactor:` and the whole summary, and `cz check` accepts it

#### Scenario: A summary of the plan that does not fit
- **WHEN** the summary of the plan gives a title over the limit
- **THEN** the title takes the summary of the issue

#### Scenario: A long step title
- **WHEN** the title of a task group makes the first line of the step commit longer than 72 characters
- **THEN** `cz check` accepts the message, and its body holds the title of the group

#### Scenario: A long message of a job commit
- **WHEN** a job commits with a first line of 92 characters
- **THEN** the commit has a first line within the limit, and its body holds the whole message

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
