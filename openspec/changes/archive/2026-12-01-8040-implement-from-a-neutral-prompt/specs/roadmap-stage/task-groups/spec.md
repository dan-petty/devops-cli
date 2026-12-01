## MODIFIED Requirements

### Requirement: The stage writes the mark before each verification command
The stage job SHALL write the code span of each `Verification:` line it writes as `$` and a space followed by the command, for a task that tests, a task that implements and a task that documents, so that the plan reader reads the command.

#### Scenario: A staged group
- **WHEN** the stage job writes the tasks of a `behavior` group with the `verify` command `uv run devops ci test tests/test_sample.py`
- **THEN** the `Verification:` line of each of its first two tasks holds the code span `$ uv run devops ci test tests/test_sample.py`, and `parse_task_groups` reads the command without the mark

## REMOVED Requirements

### Requirement: Scoped tests in plan reads
**Reason**: The stage job runs no test selector of the implement job (#8040).
**Migration**: None.

### Requirement: Existing reads preserved
**Reason**: The stage job runs no test selector of the implement job (#8040).
**Migration**: None.

### Requirement: No scoped tests
**Reason**: The stage job runs no test selector of the implement job (#8040).
**Migration**: None.

### Requirement: Missing scoped test path
**Reason**: The stage job runs no test selector of the implement job (#8040).
**Migration**: None.
