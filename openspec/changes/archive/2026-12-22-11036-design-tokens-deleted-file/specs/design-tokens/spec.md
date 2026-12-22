## ADDED Requirements

### Requirement: CI compares the committed token outputs with the build
The job `Design Tokens` of `.github/workflows/design-tokens.yml` SHALL run `make design-tokens`. It SHALL then fail when the build changes, adds or removes a file of `docs/assets/css/` or `src/devops_cli/design/`.

#### Scenario: Each difference from the build fails the step
- **WHEN** the test runs the script of the step `Check the Committed Token Outputs` after a build that changes, adds or removes an output
- **THEN** the script exits 1 and its output names the file

#### Scenario: An equal build passes the step
- **WHEN** the test runs the same script after a build that leaves each output as git holds it
- **THEN** the script exits 0
