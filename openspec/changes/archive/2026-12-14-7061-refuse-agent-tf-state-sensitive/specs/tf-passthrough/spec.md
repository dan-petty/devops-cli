## MODIFIED Requirements

### Requirement: Show pass-through

The `devops tf show` command SHALL run `tofu show` in `<directory>` and forward every remaining argument unchanged for a person caller, while refusing `-json` and `-show-sensitive` for an agent caller.

#### Scenario: Show JSON reaches tofu

- **WHEN** a test runs `devops tf show <dir> -json` as a person caller with a fake `tofu` executable
- **THEN** the fake records `tofu show -json` and the working directory `<dir>`
