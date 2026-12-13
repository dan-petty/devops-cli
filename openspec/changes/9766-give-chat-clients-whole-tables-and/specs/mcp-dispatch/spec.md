# Spec Delta

## ADDED Requirements

### Requirement: The child renders for a wide terminal

The dispatcher SHALL set `COLUMNS` to `160` in the environment of the child `devops` process. The value SHALL override a `COLUMNS` that the caller passes. The dispatcher SHALL remove trailing spaces from each line of the output that it returns.

#### Scenario: A generated tool returns a 120-column table

- **WHEN** a test in `tests/ai/mcp/test_mcp_dispatcher.py` runs a generated tool whose stub child renders a 120-column Rich table at the width of the `COLUMNS` in its environment
- **THEN** the child environment holds `COLUMNS=160`, each column head is whole, and no output line ends with a space
