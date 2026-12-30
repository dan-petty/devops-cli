# Spec Delta

## REMOVED Requirements

### Requirement: The repository and token build hold no Homepage bundle
**Reason**: The files are deleted, and no program reads their names. Only a person who adds the bundle again makes the check fail.
**Migration**: The requirement "CI compares the committed token outputs with the build" finds each output that no config writes.
