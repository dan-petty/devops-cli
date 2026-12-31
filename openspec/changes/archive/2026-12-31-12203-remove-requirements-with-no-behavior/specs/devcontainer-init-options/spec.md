# Spec Delta

## REMOVED Requirements

### Requirement: Usage guide shows no removed option
**Reason**: The removal is complete. The requirement states only that a guide does not name a deleted option.
**Migration**: The requirement "Command reference is current" states which options the generated reference shows, and the hook `docs-check` refuses an option that the command does not have, in the usage guide too.
