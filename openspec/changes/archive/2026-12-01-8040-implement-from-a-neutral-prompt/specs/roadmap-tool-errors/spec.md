## MODIFIED Requirements

### Requirement: Nonzero exit class
The implement runner SHALL count an exit status that is not 0 as `outcome="error"` and `error_class="exit_nonzero"`.

#### Scenario: Nonzero exit
- **WHEN** a fake `run_command` call exits with status 2
- **THEN** the counter increases for `error_class="exit_nonzero"`
