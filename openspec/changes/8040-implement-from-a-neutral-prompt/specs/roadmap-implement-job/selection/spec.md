## ADDED Requirements

### Requirement: The job leaves out an item whose plan openspec refuses
The implement selection SHALL run `openspec validate <change> --type change --no-interactive` on an export of the OpenSpec folder of the revision of an item, and SHALL leave the item out when it fails, or when an issue that `## Dependencies` of the proposal names is open. A plan SHALL need no numbered task group and no `Reads:`, `Changes:` or `Verification:` line. A Staged item whose branch head holds only the archived change SHALL get no check.

#### Scenario: A plan that fails the validation
- **WHEN** `openspec validate` refuses the change of a Planned item
- **THEN** the job selects no target, and the reason holds the output of the validation

#### Scenario: A plan with plain tasks
- **WHEN** `tasks.md` holds checkboxes with no numbered group, and the change validates
- **THEN** the job selects the item

#### Scenario: A branch whose change is archived
- **WHEN** the branch head of a Staged item holds the archived change and no active one, and a person comments `implement: retry`
- **THEN** the job selects the item

## REMOVED Requirements

### Requirement: The plan check reads the base specs once for each run
**Reason**: The selection runs `openspec validate` and reads no base spec (#8040).
**Migration**: None.

### Requirement: The job reads the record of a removal from the default branch
**Reason**: No job checks a removed test against the record of a plan (#8040).
**Migration**: None.

### Requirement: The job leaves out an item whose plan fails the check
**Reason**: The requirement `The job leaves out an item whose plan openspec refuses` replaces it (#8040).
**Migration**: None.
