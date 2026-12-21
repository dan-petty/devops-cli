## MODIFIED Requirements

### Requirement: The review reads the namespaces of its repository
A review SHALL resolve its namespaces once, before its first fact and before the SRE section. They SHALL be the setting `roadmap.project_review.namespaces` when it lists names, else the namespaces that carry the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` of its repository. Each fact, the row check of each `rows` fact and the SRE section SHALL use that one result. When no namespace carries the labels, each fact that holds `{namespaces}` SHALL be skipped with a reason.

#### Scenario: The review reads the namespaces of its repository
- **WHEN** a review runs for a repository with no labeled namespace
- **THEN** each fact that holds `{namespaces}` is `skipped`, its reason says that no namespace carries the labels, and its query holds `<namespaces of the repository labels>` and no `namespace=~""`

#### Scenario: A rows fact before the first namespaces fact reads the labeled namespaces
- **WHEN** a review with an empty setting reads a `rows` fact before the first fact that holds `{namespaces}`
- **THEN** the dispatcher sends the read of the labels once, before the first fact query, and the rows fact is checked against the labeled namespaces

#### Scenario: The run gives one result to the SRE section
- **WHEN** a review runs with an empty setting
- **THEN** the review sends the read of the labels once, and the SRE section gets the namespaces of that read

## ADDED Requirements

### Requirement: The SRE error timeline reads the namespaces of the review
The SRE section SHALL read the Loki error lines of the namespaces of the review only. With no namespace, it SHALL send no Loki read, and `incident.error_log_reason` SHALL give the reason. No read SHALL use a matcher of all namespaces.

#### Scenario: The SRE timeline reads the namespaces of the review
- **WHEN** the namespaces of the review are `devops` and `llm`
- **THEN** the Loki query of the SRE timeline is `{namespace=~"devops|llm"} |~ "(?i)error"`

#### Scenario: No namespace skips the error lines with a reason
- **WHEN** the review has no namespace, because no namespace carries the labels or because the read of the labels failed
- **THEN** the SRE section sends no Loki request, no timeline entry has the source `error_log`, and `incident.error_log_reason` holds the reason or the error of the read
