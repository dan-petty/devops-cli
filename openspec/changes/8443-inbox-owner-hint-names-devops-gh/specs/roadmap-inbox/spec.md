## MODIFIED Requirements

### Requirement: The inbox lists each open owner question
`devops roadmap inbox` SHALL list each open owner question as a line of kind `owner` with the item number, the age, the question and the command that answers it. The command SHALL be `devops gh issue comment <number> --repo <owner/name> --body-file <file>`, with the repository of the item, and it SHALL hold no `--body` option with a quoted answer.

#### Scenario: One open question
- **WHEN** One open item of repository `example/roadmap` holds an open owner question.
- **THEN** `devops roadmap inbox` shows one line with kind `owner`, the item number, the age, the question and the command `devops gh issue comment <number> --repo example/roadmap --body-file <file>`, and the line holds no `--body` option with a quoted answer.

#### Scenario: Each line names the repository of its item
- **WHEN** A test reads the inbox of repository `example/one` and the inbox of repository `example/two`, and each of the two repositories holds one open item with an open owner question.
- **THEN** the owner line of the first inbox names `--repo example/one`, and the owner line of the second inbox names `--repo example/two`.
