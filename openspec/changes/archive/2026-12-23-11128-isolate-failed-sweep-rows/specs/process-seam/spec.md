## ADDED Requirements

### Requirement: A missing working directory
`run_subprocess` SHALL name the working directory, and not the program, in the `stderr` of a child that cannot start because its `cwd` does not exist. The return code SHALL be 127.

#### Scenario: Git in a missing folder
- **WHEN** `run_subprocess` runs `git tag` with a `cwd` that does not exist
- **THEN** the return code is 127, and `stderr` is `Working directory '<cwd>' not found`
