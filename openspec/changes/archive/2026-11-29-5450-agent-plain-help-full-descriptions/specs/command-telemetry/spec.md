## ADDED Requirements

### Requirement: Agent group help is plain and complete
An agent caller SHALL get plain help from a group command with the full first paragraph of each command description and no width cut.

#### Scenario: Roadmap group help for an agent
- **WHEN** `devops roadmap -h` runs with an agent marker and no user-set `TYPER_USE_RICH`
- **THEN** the output holds no Rich box character, no command entry ends with `...`, and each command holds its full first paragraph

### Requirement: Person help stays Rich
A person caller SHALL get the Rich help form when `TYPER_USE_RICH` is unset.

#### Scenario: Roadmap group help for a person
- **WHEN** `devops roadmap -h` runs with no agent marker and no user-set `TYPER_USE_RICH`
- **THEN** the output holds a Rich box character

### Requirement: User Rich setting wins
A user-set `TYPER_USE_RICH` value MUST override the agent default.

#### Scenario: Agent caller sets Rich on
- **WHEN** `devops roadmap -h` runs with an agent marker and `TYPER_USE_RICH=1`
- **THEN** the output holds a Rich box character

### Requirement: Help requests are counted
A help request SHALL increment `devops_cli_help_requests_total` by 1 with `command_path` and `caller` labels.

#### Scenario: Leaf help request from an agent
- **WHEN** `devops pr create -h` runs with an agent marker
- **THEN** `devops_cli_help_requests_total` increases by 1 with `command_path` `pr create` and `caller` `agent`

### Requirement: Plain usage-error parsers accept plain text
Parsers of Click/Typer error output SHALL extract trailing hints from plain Click error text without a Rich box.

#### Scenario: Usage hint test helper parses a plain error
- **WHEN** `_hint_after_box` receives plain Click error output from `devops roadmap list`
- **THEN** it returns the `Did you mean:` hint text without a Rich box present
