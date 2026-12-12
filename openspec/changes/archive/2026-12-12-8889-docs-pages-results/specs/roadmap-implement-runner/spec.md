## MODIFIED Requirements

### Requirement: The local hooks run only programs that the runner image holds
Each `language: system` hook of `.pre-commit-config.yaml` SHALL start with `uv run`, and the tool that it runs SHALL be a dev dependency of the lock (`ast-grep-cli`, `devops`) or a program of `RUNNER_TOOLS` (`openspec`). The `pre-commit` package SHALL be a dev dependency of the lock. The hook environments SHALL be fetched at run time into the home volume, because the perimeter admits public HTTPS.

#### Scenario: A hook that needs another program
- **WHEN** a local hook of `.pre-commit-config.yaml` runs a program that is in neither `RUNNER_TOOLS` nor `NOT_IN_RUNNER`, such as `not-a-runner-tool`
- **THEN** `test_each_program_of_a_hook_is_held_or_left_out_with_a_reason` in `tests/roadmap/test_roadmap_runner_tools.py` fails and names the program

#### Scenario: The config as it is
- **WHEN** `uv run pre-commit run check-yaml --all-files --hook-stage manual` and `uv run pre-commit run uv-lock-check --all-files --hook-stage manual` pass alongside `RUNNER_TOOLS`
- **THEN** every local hook validates cleanly
