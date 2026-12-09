## ADDED Requirements

### Requirement: A command of a scenario step line must run
The docs check SHALL resolve each `devops` command that a step line (`GIVEN`, `WHEN`, `THEN` or `AND`) of a scenario in `openspec/specs/**/spec.md` names, against the command tree. A requirement line is no step line. A code span that the mark `*(example)*` follows, written after its closing backtick, is a wrong input or a quoted fragment on purpose, and SHALL need no resolution.

#### Scenario: A removed command in a step line
- **WHEN** a spec holds a step line that runs the removed command `uv run devops ci --check --only docs` *(example)*
- **THEN** the docs check reports the line and names the command `devops ci` *(example)*

#### Scenario: A marked command and a requirement line
- **WHEN** the same command is followed by the mark `*(example)*`, or stands in a requirement line outside a step
- **THEN** the docs check reports nothing for it
