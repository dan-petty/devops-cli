# Spec Delta

## REMOVED Requirements

### Requirement: GPU placement warnings hold no manual label command
**Reason**: The check searched each warning text for a deleted command. No program reads the text.
**Migration**: The requirements "GPU node without total names the tier list" and "GPU node total not accepted names the tier list" keep the instruction that a person gets. No check looks for a label command in the warning on the architecture any more. That warning names no command.
