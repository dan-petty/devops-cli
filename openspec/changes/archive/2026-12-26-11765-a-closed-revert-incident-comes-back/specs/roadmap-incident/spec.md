# Spec Delta

## ADDED Requirements

### Requirement: Closed revert issue stops a new issue
The incident job SHALL file no new issue for a revert class when an issue of that class exists in the repository, whether open or closed.

#### Scenario: Closed revert issue
- **WHEN** a test runs the incident alarm path for a revert signal and the GitHub issue search returns only a closed issue that holds the class marker
- **THEN** the GitHub client receives no `create_issue` call and the run result lists no opened issue

### Requirement: A revert class writes no repeat comment
The incident job SHALL write no repeat comment for a revert class, also when an open issue of the class holds the class marker.

#### Scenario: Open revert issue on a repeat run
- **WHEN** a test runs the incident job two times for one revert signal while an open issue holds the class marker
- **THEN** the GitHub client receives no comment request, the run result lists no commented issue, and the alarm result has `commented` set to false

### Requirement: A non-revert class still files after a closed issue
For each incident class other than `revert_on_main`, the incident job SHALL file a new issue when the search returns only a closed issue of the class and no open issue holds the class marker.

#### Scenario: Closed SLO issue
- **WHEN** a test runs the incident alarm path for an SLO signal and the GitHub search returns only a closed issue that holds the class marker
- **THEN** the GitHub client receives one `create_issue` call
