## ADDED Requirements

### Requirement: The SRE error timeline reads the namespaces of the review
The SRE section SHALL read the Loki error lines of the namespaces of the review only. With no namespace, it SHALL send no Loki read, and `incident.error_log_reason` SHALL give the reason. No read SHALL use a matcher of all namespaces.

#### Scenario: The SRE timeline reads the namespaces of the review
- **WHEN** the namespaces of the review are `devops` and `llm`
- **THEN** the Loki query of the SRE timeline is `{namespace=~"devops|llm"} |~ "(?i)error"`

#### Scenario: No namespace skips the error lines with a reason
- **WHEN** the review has no namespace, because no namespace carries the labels or because the read of the labels failed
- **THEN** the SRE section sends no Loki request, no timeline entry has the source `error_log`, and `incident.error_log_reason` holds the reason or the error of the read
