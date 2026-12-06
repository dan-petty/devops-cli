## ADDED Requirements

### Requirement: Tool constants and install lines ignore non-program tokens
`_statement_tools` SHALL collect string constants only from `BIN_*` or `*_COMMAND` upper-case names alongside call arguments, and `_install_packages` SHALL join backslash-continued lines and cut package tokens at `<`, `>`, `=`, `!`, or `~` (#8427).

#### Scenario: Key constant excluded and versioned continued install parsed
- **WHEN** source holds `_COLLECTION_KEY = "collection"`, `BIN_OPA = "opa"`, `RUNNER_COMMAND = "ansible-runner"`, and `pip install requests>=2.0 \\\n    flask==3.0`
- **THEN** `_tool_entries` returns `opa` and `ansible-runner` without `collection`, and `_install_packages` returns `requests` and `flask`
