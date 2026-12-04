## ADDED Requirements

### Requirement: implement-prompt-scopes-checks
The implement prompt SHALL tell the agent to run the narrowest command of the repository that covers its change, SHALL name no whole-suite target as a command to run, and SHALL leave the whole suite to the checks of the pull request (#8338).

#### Scenario: a small change in a repository with a large suite
- **WHEN** the agent reads step 4 of the implement prompt for a change of one file
- **THEN** the step tells it to run the narrowest covering command, and names neither `make test` nor `make lint`
