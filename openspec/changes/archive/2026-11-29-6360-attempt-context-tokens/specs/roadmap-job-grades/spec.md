## ADDED Requirements

### Requirement: Tokens recorded on refine, alternatives, and refine_judge result lines
The `refine`, `alternatives`, and `refine_judge` jobs SHALL open `attempt_context()` around each attempt so each logged result line carries `tokens=`, with nested `refine_judge` tokens isolated from `refine`, producing non-null efficiency values in `devops roadmap eval grades`.

#### Scenario: Each job logs fake model call tokens separately
- **WHEN** `refine`, `alternatives`, or `refine_judge` executes an attempt with a fake model call reporting `tokens`
- **THEN** each job's result line contains its own `tokens=` count, `refine` excludes `refine_judge` tokens, and `grade_report` computes non-null efficiency
