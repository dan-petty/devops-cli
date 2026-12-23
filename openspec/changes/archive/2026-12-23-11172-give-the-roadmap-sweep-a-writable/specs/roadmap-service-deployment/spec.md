## ADDED Requirements

### Requirement: The sweep has a writable home folder
WorkflowTemplate `roadmap-sweep` SHALL mount an `emptyDir` volume at `/home/devops`, and SHALL keep volume claim `roadmap-service-home` at `/home/devops/.data`.

#### Scenario: The onboarding row renders the template
- **WHEN** after the release, a sweep checks a repository of `service.repos`
- **THEN** the onboarding issue of that repository holds no text `Read-only file system`, or is closed
