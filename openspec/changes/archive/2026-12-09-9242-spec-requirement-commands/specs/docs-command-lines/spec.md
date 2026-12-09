## RENAMED Requirements

- FROM: `### Requirement: A command of a scenario step line must run`
- TO: `### Requirement: A command of a spec line must run`

## MODIFIED Requirements

### Requirement: A command of a spec line must run
The docs check SHALL resolve each `devops` command that a line of a spec in `openspec/specs/**/spec.md` names, against the command tree. The lines are the purpose, the headings, the requirement text and the step lines (`GIVEN`, `WHEN`, `THEN` or `AND`) of the scenarios. A code span that the mark `*(example)*` follows, written after its closing backtick, is a wrong input, a refused command or a quoted fragment on purpose, and SHALL need no resolution.

#### Scenario: A removed command in a step line
- **WHEN** a spec holds a step line that runs the removed command `uv run devops ci --check --only docs` *(example)*
- **THEN** the docs check reports the line and names the command `devops ci` *(example)*

#### Scenario: A removed command in a requirement line
- **WHEN** a requirement line of a spec names the removed command `devops ci` *(example)*
- **THEN** the docs check reports the line and names the command `devops ci` *(example)*

#### Scenario: A marked command and a requirement line
- **WHEN** the same command is followed by the mark `*(example)*`, in a step line or in a requirement line
- **THEN** the docs check reports nothing for it
