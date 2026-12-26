## ADDED Requirements

### Requirement: A line on stderr is no part of a brain answer
The answer of a tool of the brain role SHALL be the stdout alone when its command exits 0. When that command also wrote to stderr, the server SHALL log one warning with the command path and the count of the lines, and SHALL log no text of them. The answer of a command that fails SHALL hold both streams.

#### Scenario: A library warns
- **WHEN** the process fake answers `devops brain list` with a JSON page on stdout, 2 lines on stderr and exit code 0
- **THEN** the answer holds the fields of the page and no key `output`, one record names `devops brain list` and the count 2, and no record holds a text of stderr

#### Scenario: The command fails
- **WHEN** the process fake answers `devops brain show` with exit code 1 and an error on stderr
- **THEN** the answer is an error that holds that text
