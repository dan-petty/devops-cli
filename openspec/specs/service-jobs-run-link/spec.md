# service-jobs-run-link Specification

## Purpose

The Service jobs table links a Job to its run record.

## Requirements

### Requirement: The job column links to the run record
The job column of the Service jobs table SHALL link to the run record of the Job when the spec sets `roadmap_api_url`, and SHALL have no run link when it does not.

#### Scenario: The URL is set
- **WHEN** a spec sets `roadmap_api_url` to `https://example.com`
- **THEN** the job column links to `https://example.com/api/v1/roadmap/runs/${__value.raw}` with the `repo` query from the owner and repo fields

#### Scenario: The URL is empty
- **WHEN** a spec sets no `roadmap_api_url`
- **THEN** the job column holds only the link to the work log
