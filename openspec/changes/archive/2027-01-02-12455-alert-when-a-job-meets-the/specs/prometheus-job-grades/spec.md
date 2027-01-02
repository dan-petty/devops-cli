## ADDED Requirements

### Requirement: Spend-limit result count recording rule
The Loki recording rule group `roadmap-job-results` SHALL record `devops_cli:job_spend_limit:count1m`, a one-minute count of the roadmap job result lines with the failure class `spend_limit`, keyed by `roadmap_job` and `repo`. It SHALL use the selector and pipeline of `devops_cli:job_attempts:count1m` and filter `class="spend_limit"`.

#### Scenario: The Loki rule file holds the spend-limit rule
- **WHEN** `uv run pre-commit run check-yaml --all-files` runs over `k8s/devops/monitoring/loki-rules-values.yaml`
- **THEN** the YAML check passes and group `roadmap-job-results` holds `devops_cli:job_spend_limit:count1m` with the selector of `devops_cli:job_attempts:count1m`, the labels `roadmap_job` and `repo`, and the filter `class="spend_limit"`

#### Scenario: The deployed rule counts the historical stage result line
- **WHEN** after the release, an agent runs the new LogQL expression against Loki for 2027-01-02T10:15:00Z to 2027-01-02T10:25:00Z
- **THEN** the query returns 1 for the stage Job of `dan-petty/devops-cli`
