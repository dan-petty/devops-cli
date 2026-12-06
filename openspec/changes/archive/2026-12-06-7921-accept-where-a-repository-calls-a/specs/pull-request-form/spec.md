## ADDED Requirements

### Requirement: The plan form accepts a breaking change
`plan_body_problems` SHALL return no problem for the text `BREAKING CHANGE` in a plan body, and `build_plan_body` SHALL return a body that holds it. A `!` or a `BREAKING CHANGE:` footer marks a breaking change (`CONTRIBUTING.md`, section 4), and commitizen allows the footer (`commit-message-form`).

#### Scenario: A plan body that holds a breaking change
- **WHEN** `plan_body_problems` judges a valid plan body for issue 7921 that holds `BREAKING CHANGE`
- **THEN** the returned list is empty

#### Scenario: The builder keeps a breaking change
- **WHEN** `build_plan_body` builds a plan body for issue 7921 from a valid `why` that holds `BREAKING CHANGE`
- **THEN** it returns a body that holds the text, and it raises no error
