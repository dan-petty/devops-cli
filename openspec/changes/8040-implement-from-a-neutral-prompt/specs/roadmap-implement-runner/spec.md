## ADDED Requirements

### Requirement: The check of the runner image fails on a missing tool
The smoke test of the runner image SHALL run `python -m devops_cli.roadmap.runner_tools` as user 1000 on the loaded image, which checks each image tool. The check SHALL fail when an image program is not on PATH, a version command fails, or the project prints another version. It SHALL compare no other version.

#### Scenario: A tool is missing or at another version
- **WHEN** a program of the image is not on PATH, its version command exits non-zero, or the project prints a version other than the version of its installed distribution
- **THEN** the check names the tool and exits 1

#### Scenario: A tool of the devtools image prints any version
- **WHEN** the version command of a tool that the devtools image gives exits 0
- **THEN** the check of the tool passes, and the check runs only that version command

#### Scenario: Every tool passes
- **WHEN** every version command of an image tool exits 0, and the project prints its installed version
- **THEN** the check prints the number of image tools and exits 0

## MODIFIED Requirements

### Requirement: The agent and the checks of a Job find the tools of the checkout first
The shell of the agent of a Job and its `pre-commit` runs SHALL get a PATH that starts with `<checkout>/node_modules/.bin` and `<checkout>/.venv/bin`, then the PATH of the Job process. The Job process and each child that gets a token SHALL keep the PATH of the image.

#### Scenario: The shell of the agent
- **WHEN** the Job builds the shell of its agent for a checkout
- **THEN** the PATH of the shell starts with `node_modules/.bin` and `.venv/bin` of that checkout

#### Scenario: The checks of the implement Job
- **WHEN** the Job runs the hooks of the repository
- **THEN** the PATH of each `pre-commit` child starts with `node_modules/.bin` and `.venv/bin` of the checkout

### Requirement: A network git call of the implement job runs in a folder that no agent wrote
Each git call of the implement job that reaches `origin` SHALL run in a folder that no agent wrote: the new clone of `prepare` in the run folder, before the agent phase, or the new repository of `publish`. Each git call of `prepare` and `publish` SHALL set `CONST_GIT_ISOLATED_CONFIG_ENV` and get the helper of `gh` from `-c` values. `publish` SHALL give its calls a home folder of the run. No network call with the token SHALL touch the clone of the agent phase.

#### Scenario: A credential helper in the clone
- **WHEN** the agent adds a credential helper and a `pre-push` hook to the configuration of its clone
- **THEN** `publish` pushes from its own repository, and neither program runs

#### Scenario: Programs that the home folder of the Job names
- **WHEN** the agent writes into the git configuration of the home folder of the Job a hook folder and a credential helper that write the `GH_TOKEN` that they see
- **THEN** neither the credential helper nor a hook of that folder runs in `prepare` or `publish`

### Requirement: The runner tools table names each tool that the gate and the hooks need
`RUNNER_TOOLS` in `devops_cli.roadmap.runner_tools` SHALL list each program that a runner Job needs, its source (the base system, the devtools image, the project or the venv of the checkout), why it is there, and the command that proves it runs. `NOT_IN_RUNNER` SHALL name each program that the Job does not count on, with the reason. The module SHALL hold no tool version: the devtools image and `uv.lock` give them.

#### Scenario: A source of the gate needs a program that is in neither table
- **WHEN** a program of a `devops ci` row, of a hook of `.pre-commit-config.yaml`, of a required job of `ci.yml` or of a live-marked test is in neither `RUNNER_TOOLS` nor `NOT_IN_RUNNER`
- **THEN** a test fails and names the program

#### Scenario: A Dockerfile pin bump changes no runner code
- **WHEN** a pull request moves the tag and the digest of the devtools image in `Dockerfile`
- **THEN** it changes no line of `src/devops_cli/roadmap/runner_tools.py`, because `RUNNER_TOOLS` holds no version

### Requirement: The runner image holds pre-commit
`RUNNER_TOOLS` SHALL name `pre-commit` as a tool of the devtools image, so the check of the image runs it.

#### Scenario: The check of the image
- **WHEN** `python -m devops_cli.roadmap.runner_tools` runs
- **THEN** it runs `pre-commit --version`

## REMOVED Requirements

### Requirement: A Job builds the coder environment of its checkout
**Reason**: The agent runs the setup commands of the repository, so no Job builds an environment (#8040).
**Migration**: None.

### Requirement: The hook commands of a Job lock nothing
**Reason**: The agent runs the setup commands of the repository, so no Job builds an environment (#8040).
**Migration**: None.

### Requirement: A failed bootstrap ends the Job before its first agent step
**Reason**: The agent runs the setup commands of the repository, so no Job builds an environment (#8040).
**Migration**: None.

### Requirement: The bootstrap uses the uv seed when it fits
**Reason**: The agent runs the setup commands of the repository, so no Job builds an environment (#8040).
**Migration**: None.

### Requirement: The base replay of a step runs the pytest of the checkout
**Reason**: The agent runs the setup commands of the repository, so no Job builds an environment (#8040).
**Migration**: None.

### Requirement: Scoped implement static checks omit constructs
**Reason**: The agent runs the setup commands of the repository, so no Job builds an environment (#8040).
**Migration**: None.

### Requirement: The runner tool check fails on a missing tool
**Reason**: The requirement `The check of the runner image fails on a missing tool` replaces it (#8040).
**Migration**: None.
