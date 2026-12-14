## MODIFIED Requirements

### Requirement: The implement job runs on three phases
`devops roadmap implement --confirm` SHALL take `--phase prepare|agent|publish` and `--work <folder>` (#3702, #8540). `prepare` and `publish` SHALL hold the App token and run no code of the pull request; `agent` SHALL hold the model key only. In a runner, `--confirm` with no `--phase` or with `--phase all` SHALL exit 2 with a parser usage error. Each phase SHALL first make the process unreadable to its children.

#### Scenario: Confirmed run in a runner without phase exits 2
- **WHEN** `roadmap.implement.in_runner` is true and `roadmap implement --item 1 --confirm` runs with no `--phase`
- **THEN** the command writes a parser usage error, exits 2, and runs no phase

#### Scenario: The phases in separate calls
- **WHEN** `prepare`, `agent` and `publish` run in three calls on one run folder
- **THEN** the item reaches the draft

#### Scenario: The agent phase with a GitHub token
- **WHEN** `--phase agent` starts in an environment that holds `GH_TOKEN`
- **THEN** the command refuses before it reads the inputs
