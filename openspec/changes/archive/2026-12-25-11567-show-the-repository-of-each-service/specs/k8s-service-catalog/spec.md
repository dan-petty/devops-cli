# k8s-service-catalog Specification Delta

## ADDED Requirements

### Requirement: Repository from Application labels
The catalog SHALL take the repositories of a service from the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` of its Applications. It SHALL show each repository one time, in ascending order, in the column `Repository` of the markdown file and in the field `repositories` of the JSON output.

#### Scenario: Two labels give one repository
- **WHEN** the Application of a service has the owner label `dan-petty` and the repo label `homelab`
- **THEN** `repositories` of the service is `["dan-petty/homelab"]`, and its row shows `dan-petty/homelab`

#### Scenario: Two Applications name different repositories
- **WHEN** the labels of the two Applications of a service give `dan-petty/other` and `dan-petty/homelab`
- **THEN** `repositories` is `["dan-petty/homelab", "dan-petty/other"]`, and the row shows `dan-petty/homelab, dan-petty/other`

### Requirement: The check refuses an Application with no repository labels
`devops k8s catalog --check` SHALL exit 1 when an Application of a service lacks one of the two repository labels or has an empty value for it, with each `--format`. The error SHALL name the service and the Application.

#### Scenario: An Application has no repo label
- **WHEN** a test runs `devops k8s catalog --check` for a service whose Application has only the label `roadmap.devops-cli/owner`
- **THEN** the command exits 1, and the error names the service and the Application

### Requirement: A service with no Application has no repository
The catalog SHALL accept a service with an empty list `applications`, show no repository for it, and pass the check of the repository labels.

#### Scenario: A service has no Application
- **WHEN** an entry of `catalog.toml` has `applications = []`, and a test writes the catalog and runs `devops k8s catalog --check`
- **THEN** `repositories` is empty, the cell `Repository` of the row is empty, and the check exits 0
