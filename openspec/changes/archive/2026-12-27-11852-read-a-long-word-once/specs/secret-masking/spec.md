## ADDED Requirements

### Requirement: The host mask reads a word one time
`mask_private_hosts` SHALL need a time that grows with the length of the text, also for one long word of letters, digits, dots, hyphens and underscores. The mask of a private host name SHALL start at the first character of its word, so no part of the name stays in the text. A text with only dots and hyphens before the last part names no host and SHALL stay.

#### Scenario: A word of 400 KB
- **WHEN** a test masks a word of 400 KB that repeats `a.`, `a-`, `00-`, `_`, `.` or `-.` and holds no private host
- **THEN** the text comes back as it was, before the limit of pytest-timeout

#### Scenario: A name after another character
- **WHEN** a test masks a private host name after `-`, `--`, `.`, `_`, `a.b-` or a letter outside ASCII
- **THEN** no part of the name stays in the text

#### Scenario: A relative import
- **WHEN** a test masks `from ..local import x`, `...internal` or `ls -.local/bin`
- **THEN** the text comes back as it was
