## MODIFIED Requirements

### Requirement: Resolve cited command spans
The plan check SHALL resolve every `devops` command span in the Feasibility text and the task text against the real command tree, except a span that is the name of a spec requirement.

#### Scenario: Unknown subcommand is refused
- **WHEN** A plan cites `uv run devops ai ast-graph --help`.
- **THEN** The check returns a problem that names `ai ast-graph` and refuses the plan.

## ADDED Requirements

### Requirement: A code span that is a requirement name is no command
The plan check SHALL find no command in a code span that equals the name of a requirement of a base spec or of the spec delta of the plan. A span that adds a word or an option to such a name SHALL stay a command.

#### Scenario: The name of a base requirement
- **WHEN** A plan cites the span `devops pr describe prints the title and the body`, and a base spec holds a requirement with that name.
- **THEN** The check returns no command-resolution problem for that span.

#### Scenario: The name of a requirement of the delta
- **WHEN** A task names the span `devops pr describe has a JSON format`, and the delta of the plan adds a requirement with that name.
- **THEN** The check returns no command-resolution problem for that span.

#### Scenario: A name with one more option
- **WHEN** A plan cites `devops pr describe has a JSON format --bogus`, and a base spec holds only the name before the option.
- **THEN** The check returns a problem for that span.

### Requirement: A command between two backticks ends at the second backtick
The plan check SHALL end a command that a sentence cites between two backticks at the second backtick, and SHALL resolve all of its words as the words of a code span.

#### Scenario: A quoted source line holds a command
- **WHEN** A plan quotes a source line between backticks, and the line holds `uv run devops docs generate` between backticks of its own.
- **THEN** The check returns no command-resolution problem.

#### Scenario: A quoted source line holds a wrong command
- **WHEN** The command of the quoted line is `uv run devops docs bogus`.
- **THEN** The check returns a problem that names `bogus`.
