## MODIFIED Requirements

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
