## MODIFIED Requirements

### Requirement: The runner tools table names each tool that the gate and the hooks need
`RUNNER_TOOLS` in `devops_cli.roadmap.runner_tools` SHALL list each program that a runner Job needs, its source (the base system, the devtools image, the project or the venv of the checkout), why it is there, and the command that proves it runs. `NOT_IN_RUNNER` SHALL name each program that the Job does not count on, with the reason. The module SHALL hold no tool version: the devtools image and `uv.lock` give them.

#### Scenario: A source of the gate needs a program that is in neither table
- **WHEN** a program of a hook of `.pre-commit-config.yaml`, of a required job of `ci.yml` or of a live-marked test is in neither `RUNNER_TOOLS` nor `NOT_IN_RUNNER`
- **THEN** a test fails and names the program

#### Scenario: A Dockerfile pin bump changes no runner code
- **WHEN** Renovate moves the tag and the digest of the devtools image in `Dockerfile`
- **THEN** its pull request changes no line of `src/devops_cli/roadmap/runner_tools.py`, because `RUNNER_TOOLS` holds no version

## ADDED Requirements

### Requirement: Each program that a roadmap step requires is a tool of the image
`RUNNER_TOOLS` SHALL hold each program that a module of `src/devops_cli/roadmap/steps/` passes to `require_binary` as an image tool, with source `base`, `devtools` or `project`. A Service step runs in the runner image with no setup of a checkout, so a program of source `checkout` or a program in `NOT_IN_RUNNER` does not meet this requirement. The docs-audit step needs `rumdl` and `vale`, and the pages-health step needs `lychee`.

#### Scenario: A step requires a program that is not a tool of the image
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_runner_tools.py` runs, and a module of `roadmap/steps` calls `require_binary` with a program that is not in `IMAGE_TOOLS`
- **THEN** the test `test_each_program_that_a_step_requires_is_a_tool_of_the_image` fails and names the program with the file and line of each call

#### Scenario: The smoke stage checks the programs of the steps
- **WHEN** the stage `runner-smoke` of `smoke.Dockerfile` runs `python -m devops_cli.roadmap.runner_tools` on the runner image
- **THEN** the check runs `rumdl --version`, `vale --version` and `lychee --version`, and the build fails when one of them is missing or exits with a status other than 0
