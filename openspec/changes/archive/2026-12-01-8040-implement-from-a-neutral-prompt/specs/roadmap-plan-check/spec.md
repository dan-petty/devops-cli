## MODIFIED Requirements

### Requirement: The reader judges every verification command
The plan reader SHALL judge each code span of each `Verification:` line of a group with `verification_problem`, and SHALL raise `PlanReadError` for `tasks.md` that names each span that is outside the project form.

#### Scenario: A later task names a refused command
- **WHEN** the second task of a group names the verification `helm template loki`
- **THEN** `read_change` raises `PlanReadError` that names the command and the reason.
