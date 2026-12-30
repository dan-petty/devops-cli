# Spec Delta

## REMOVED Requirements

### Requirement: The intake shadow text names the Jev pass-through
**Reason**: The requirement asks for words of a document that no program reads. Its test found no fault of intake.
**Migration**: None. The requirement `Shadow mode answers beside the triage model` holds the behavior of mode `shadow`.

### Requirement: Shadow docstring
**Reason**: The requirement asks for words of a docstring that no program reads.
**Migration**: None. The requirement `Shadow answer error` holds the behavior: `observation_of` raises `ShadowError` for a missing answer.
