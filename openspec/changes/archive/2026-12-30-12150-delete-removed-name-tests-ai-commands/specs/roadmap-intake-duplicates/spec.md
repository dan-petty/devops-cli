# Spec Delta

## REMOVED Requirements

### Requirement: The intake evaluation runs in the eval group
**Reason**: It demanded the absence of a command that is gone, and a word in the help of its group. Click refuses each unknown command and writes the list of the commands of a group.
**Migration**: The requirement "The eval group runs the intake evaluation" keeps the behavior.

## ADDED Requirements

### Requirement: The eval group runs the intake evaluation
The CLI SHALL run the intake duplicate evaluation as `devops roadmap eval intake`.

#### Scenario: The eval group holds intake
- **WHEN** A user runs `devops roadmap eval intake --help`.
- **THEN** The command exits 0 and its help text names the intake duplicate evaluation.
