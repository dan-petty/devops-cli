## ADDED Requirements

### Requirement: Row 10 requires no result of a feature that the plan lacks
When `GET /repos/<repo>/code-quality/setup` answers 404, row 10 SHALL add no `code_quality` rule
of the baseline, and it SHALL write a warning line that says so.

#### Scenario: The plan has no Code Quality
- **WHEN** the baseline ruleset holds a `code_quality` rule, the live ruleset equals the rest of
  the baseline and GitHub answers 404 for the Code Quality setup
- **THEN** row 10 is `present`, and it warns that the baseline adds no `code_quality`
