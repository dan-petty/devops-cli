# roadmap-command-help Specification

## Purpose
The help of the long `devops roadmap` job commands: how long it is and where the rest of the description lives. `devops roadmap --help` lists each command with the start of its help, so a long help hides the list. The long description of each job is in one page under `docs/roadmap/`.

## Requirements

### Requirement: The help of a job command is a short summary that names its page
The help of each of the commands `devops roadmap intake`, `refine`, `alternatives`, `stage`, `implement` and `inbox` SHALL be a summary of at most three sentences. It SHALL name the page `docs/roadmap/<command>.md`, and that page SHALL exist in the repository. The help of an option is not part of this requirement.

#### Scenario: The summary is short
- **WHEN** the help of each of the six commands is split into sentences
- **THEN** none has more than three sentences

#### Scenario: The page exists
- **WHEN** the help of one of the six commands is read
- **THEN** it names `docs/roadmap/<command>.md` for that command, and the file is in the repository

### Requirement: Group help names the pipeline
The roadmap group help (`HELP.roadmap.app` and `devops roadmap --help`) SHALL name the plan and implement pipeline.

#### Scenario: Group help text
- **WHEN** a test reads `HELP.roadmap.app` or invokes `devops roadmap --help`
- **THEN** the help text names the plan and implement pipeline

### Requirement: Roadmap commands are split by kind across dedicated modules
`src/devops_cli/commands/roadmap.py` SHALL register the job commands defined in `src/devops_cli/commands/roadmap_jobs.py`, the item commands defined in `src/devops_cli/commands/roadmap_items.py`, and the `eval`, `review`, and `step` sub-apps, while both modules SHALL import their shared store, target, exit, mode, and refuse helpers from `src/devops_cli/commands/roadmap_shared.py`.

#### Scenario: Command module ownership and shared helpers
- **WHEN** a test inspects `devops_cli.commands.roadmap.app.registered_commands` and `devops_cli.commands.roadmap_shared`
- **THEN** the job callbacks (`intake`, `refine`, `alternatives`, `retitle`, `consolidate`, `stage`, `implement`, `run`, `repair`) have `__module__ == "devops_cli.commands.roadmap_jobs"`, the item callbacks (`claim`, `release`, `return`, `explain`, `follow`, `inbox`, `plan-check`, `plan-recheck`, `registries`) have `__module__ == "devops_cli.commands.roadmap_items"`, `_open_store`, `_target`, `_exit_on_failure`, `_one_mode`, and `_refuse` live in `devops_cli.commands.roadmap_shared`, and every registered command and sub-app remains intact
