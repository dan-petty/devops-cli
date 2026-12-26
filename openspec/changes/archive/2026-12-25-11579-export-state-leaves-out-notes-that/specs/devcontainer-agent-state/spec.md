## ADDED Requirements

### Requirement: A note with the path of a file is in the archive
The archive SHALL hold a memory note in which the word `token` stands before the path of a file and that holds no secret.

#### Scenario: The path of a document and of a mounted file
- **WHEN** one memory note holds ``The token: `docs/TESTING.md` tells how.`` and another holds `x-token=/var/run/secrets/app/token`
- **THEN** the archive holds the two notes
- **AND** the list of files that the command left out is empty

### Requirement: The help says why no option includes a file
`devops devcontainer export-state` SHALL have no option that includes a file that the command left out. Its help SHALL say so and give the reason and the step to do by hand.

#### Scenario: The help of the export
- **WHEN** a person runs `devops devcontainer export-state --help`
- **THEN** the text says that no option includes a file that it left out, because such an option goes around the check for secrets
