## ADDED Requirements

### Requirement: The review reads the namespaces of its repository
A review SHALL read workloads only from the namespaces whose labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` name its repository, unless the setting `roadmap.project_review.namespaces` lists namespaces. With no namespace, each workload fact SHALL be skipped with a reason.

#### Scenario: The review reads the namespaces of its repository
- **WHEN** No namespace carries the labels
- **THEN** a review runs for a repository with no labeled namespace
