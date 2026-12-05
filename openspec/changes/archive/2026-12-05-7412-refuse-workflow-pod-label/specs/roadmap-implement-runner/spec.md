## ADDED Requirements

### Requirement: The policy refuses the Workflow pod label on a Service Job
The policy SHALL refuse a Job whose pod template carries the label key `workflows.argoproj.io/workflow`.

#### Scenario: A labeled Service Job
- **WHEN** a Service Job carries the label key `workflows.argoproj.io/workflow` on its pod template
- **THEN** the `roadmap-service-jobs` validation rule refuses the Job and names `workflows.argoproj.io/workflow`
