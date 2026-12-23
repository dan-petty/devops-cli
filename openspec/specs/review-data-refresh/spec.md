# review-data-refresh Specification

## Purpose

Ensure the daily `review-data` WorkflowTemplate finds the repository clones maintained by `roadmap-sweep`.

## Requirements

### Requirement: review-data scans the sweep clone path
`k8s/devops/workflowtemplate-review-data.yaml` SHALL scan `roadmap/*/*/clone` relative to its `roadmap-service-home` mount path (`/home/devops/roadmap/*/*/clone`) while keeping its output directory at `/home/devops/.data/review-data`.

#### Scenario: review-data matches roadmap-sweep clone location
- **WHEN** `tests/k8s/test_review_data_clone_path.py` compares the `home` PVC mount paths of `roadmap-sweep` and `review-data`
- **THEN** `review-data` scans `/home/devops/roadmap/*/*/clone` and not `/home/devops/.data/roadmap/*/*/clone`
