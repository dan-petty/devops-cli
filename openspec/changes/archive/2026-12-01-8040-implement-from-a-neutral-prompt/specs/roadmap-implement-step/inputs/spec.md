## MODIFIED Requirements

### Requirement: A group is a heading at the top level of the file
`parse_task_groups` SHALL take a `## <n>. <title>` heading as the start of a group only when the heading is at the top level of `tasks.md`. A heading inside a list item or a quote SHALL be text of that item.

#### Scenario: A heading in a list item
- **WHEN** `tasks.md` holds the group 1 and, after it, a list item `- ## 2. Extra` with a task under it
- **THEN** the parsed groups are the group 1 only

#### Scenario: A heading in a quote
- **WHEN** `tasks.md` holds a quote `> ## 2. Extra` after the group 1
- **THEN** the parsed groups are the group 1 only

## REMOVED Requirements

### Requirement: A step refuses an input that does not fit the window
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The inputs of a step are fixed
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The step writes nothing to GitHub and a dry run makes no request
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: A step writes tasks.md back to its text before the run
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The routes name the documents of a group
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The rules in the message are data and are bounded
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The prompt lists the local commands of the catalog
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The implement prompt forbids polling
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: A step reads the test form that a task names
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: A step refuses a test that does not match the form of its task
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The issue section of a step holds the refined criteria and no HTML comment
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The implement prompt gives the count of extra turns
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The job makes the scratch directory before the first step
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The prompt names create_directory for a new directory
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The second attempt adds the repository map
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: A step reads every trusted comment of the item
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The comments of a step say when the plan merged
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The comments never take a step over the window
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The implement prompt lists the tools of the registry
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The code-intelligence commands of the catalog are read-only
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: A checkout with no AGENTS.md gets the generic rules
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: The generic rules name no toolchain that the checkout lacks
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: Implement section text stops at job block markers
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.

### Requirement: Implement prompt renders trusted base-commit hook IDs
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.
