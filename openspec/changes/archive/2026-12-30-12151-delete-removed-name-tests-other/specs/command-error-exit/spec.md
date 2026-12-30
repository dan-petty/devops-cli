# Spec Delta

## REMOVED Requirements

### Requirement: Manual detail slices are removed
**Reason**: The check reads the source for two spellings of a slice. A slice with another number passes, and a repeated cut changes no output.
**Migration**: The requirement "Details bound in the base exception" holds the limit, and its scenario builds an error with long values.
