# Spec Delta

## MODIFIED Requirements

### Requirement: The start check covers each set that the Service App mints
`SERVICE_PERMISSION_SETS` SHALL hold `ROW_TOKEN_PERMISSIONS` and each permission set that the Service App mints for the Service and for the cluster jobs, with the read set of the resolve pod, the pages-health set, the incident set and the task set. `check_installation_grant()` SHALL compare the union of these sets with the grant of each installation. The tuple SHALL NOT hold `CONST_RENOVATE_GITHUB_APP_TOKEN_PERMISSIONS`, because the Renovate App mints that set.

#### Scenario: The read set of the resolve pod is in the check
- **WHEN** a test in `tests/github/test_service_app_grant.py` reads `SERVICE_PERMISSION_SETS`
- **THEN** the tuple holds these sets and no other set: `ROW_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_PUBLISH_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` and `CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS`, in that order
