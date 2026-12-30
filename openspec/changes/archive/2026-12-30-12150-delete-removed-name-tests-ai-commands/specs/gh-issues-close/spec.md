# Spec Delta

## REMOVED Requirements

### Requirement: Edit delegates to gh issue edit
**Reason**: It demanded that two deleted options exit 2. Click refuses each unknown option, so that check finds no fault of the product.
**Migration**: The requirement "Edit passes its flags to gh issue edit" keeps the behavior.

## ADDED Requirements

### Requirement: Edit passes its flags to gh issue edit
`devops gh issue edit <number>` SHALL pass `--title`, `--body`, `-F/--body-file`, `--milestone`, `--remove-milestone`, `--add-label`, `--remove-label`, `--add-assignee`, `--remove-assignee`, and `-R/--repo` directly to `gh issue edit` once with zero REST lookups.

#### Scenario: Edit passes gh flags
- **WHEN** the user runs `devops gh issue edit 7 --remove-milestone --add-label x --add-assignee octocat --remove-assignee hubot -F body.md --dry-run`
- **THEN** it prints the planned `gh issue edit` argv with zero requests
