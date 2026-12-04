## ADDED Requirements

### Requirement: The plan recheck judges a body with the refusal of the repository
The plan recheck SHALL pass the fact `pull_request.refuse_breaking` of the project profile of its clone to `plan_texts`, so that a body that holds `BREAKING CHANGE` is a refusal of the gate `candidate` only where the repository asks for the refusal.

#### Scenario: A merged plan of a repository that asks for the refusal
- **WHEN** the clone of the recheck holds a project file that sets `[pull_request] refuse_breaking = true`, and the body candidate of a folder holds `BREAKING CHANGE`
- **THEN** the folder reports a refusal of the gate `candidate` that names the `form_body_breaking` text

#### Scenario: A merged plan of a repository that asks for nothing
- **WHEN** the clone of the recheck holds no project file, and the body candidate of a folder holds `BREAKING CHANGE`
- **THEN** the folder reports no refusal of the gate `candidate`
