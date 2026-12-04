## ADDED Requirements

### Requirement: The stage job builds a plan body with the refusal of the repository
The stage job SHALL pass the fact `pull_request.refuse_breaking` of the project profile of its clone to `pull_request_body` and to `plan_texts`, so that a body that holds `BREAKING CHANGE` goes back to the model only where the repository asks for the refusal.

#### Scenario: A repository that asks for the refusal
- **WHEN** the clone of the publish phase holds a project file that sets `[pull_request] refuse_breaking = true`, and the body candidate holds `BREAKING CHANGE`
- **THEN** the publish builds no body, and the refusal names the `form_body_breaking` text

#### Scenario: A repository that asks for nothing
- **WHEN** the clone of the publish phase holds no project file, and the body candidate holds `BREAKING CHANGE`
- **THEN** the published body holds the text of the candidate
