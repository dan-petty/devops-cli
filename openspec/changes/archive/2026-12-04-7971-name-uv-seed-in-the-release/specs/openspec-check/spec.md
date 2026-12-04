## ADDED Requirements

### Requirement: A release image that the requirement omits
`devops openspec check` SHALL read the matrix of the job `image` of `.github/workflows/publish.yml` and the statement of the requirement `One build per image` of `openspec/specs/release-images/spec.md`, and SHALL report each image of the matrix that the statement does not name, with the requirement and the workflow. A checkout without either file SHALL report no finding of this check.

#### Scenario: The gate names the image that the requirement omits
- **WHEN** `devops openspec check` runs on a checkout whose requirement `One build per image` names `service`, `runner` and `mcp-server`, and whose matrix names those three and `uv-seed`
- **THEN** the run exits 1, and the finding names `uv-seed`, the requirement `One build per image` and `.github/workflows/publish.yml`

#### Scenario: The gate passes when the requirement names each image
- **WHEN** `devops openspec check` runs on a checkout whose requirement `One build per image` names the four images of the matrix
- **THEN** this check reports no finding, and the run exits 0 when no other check reports one
