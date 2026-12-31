# Spec Delta

## REMOVED Requirements

### Requirement: Documentation drops removed scan features
**Reason**: The removal is complete. The requirement states only that the documents do not name a deleted command and a deleted option.
**Migration**: The hook `docs-check` refuses a command or an option in a document that `devops` does not have.
