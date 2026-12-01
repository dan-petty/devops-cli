## ADDED Requirements

### Requirement: An amendment adds no undeclared documents check
`judge` SHALL refuse a request whose new text of the group adds a verification command that is the documents check of a preset which the toolchain preset of the repository does not declare. The reason SHALL name the command.

#### Scenario: A task with the check in a neutral repository
- **WHEN** a `task` request of a `neutral` repository gives `uv run devops ci docs` as its `verify`
- **THEN** `judge` returns `Refused` with a reason that names the command, and `tasks.md` does not change

#### Scenario: The same request in a devops-cli repository
- **WHEN** the same request comes from a `devops-cli` repository
- **THEN** `judge` returns `Applied`
