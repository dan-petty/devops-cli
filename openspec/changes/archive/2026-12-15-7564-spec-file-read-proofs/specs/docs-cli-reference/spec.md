## MODIFIED Requirements

### Requirement: README.md holds no generated block
`README.md` SHALL link `docs/CLI_REFERENCE.md` and SHALL hold no command matrix. `devops docs` SHALL have no command and no option that writes or checks a block of `README.md`.

#### Scenario: devops docs has no README sync
- **WHEN** a test reads the command tree of `devops docs`
- **THEN** no command name and no option name holds `readme`

#### Scenario: The README links the CLI reference
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** it holds a link to `docs/CLI_REFERENCE.md`, no command matrix marker and no command matrix table
