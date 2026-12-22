## MODIFIED Requirements

### Requirement: CI compares the committed token outputs with the build
The job `Design Tokens` of `.github/workflows/design-tokens.yml` SHALL run `make design-tokens`, which SHALL delete each token output before it builds the outputs and SHALL delete no hand-written file. The job SHALL then fail when the build changes, adds or removes a file of `docs/assets/css/` or `src/devops_cli/design/`, and when git holds a token output that no config and no `cat` line writes.

#### Scenario: Each difference from the build fails the step
- **WHEN** the test runs the script of the step `Check the Committed Token Outputs` after a build that changes, adds or removes an output
- **THEN** the script exits 1 and its output names the file

#### Scenario: An equal build passes the step
- **WHEN** the test runs the same script after a build that leaves each output as git holds it
- **THEN** the script exits 0

#### Scenario: The build deletes a stale output and no hand-written file
- **WHEN** the test runs the first line of the target `design-tokens` on a copy of the two folders that also holds a token output that no source builds
- **THEN** the line deletes that output and each output of a config or a `cat` line, and it keeps each hand-written file
