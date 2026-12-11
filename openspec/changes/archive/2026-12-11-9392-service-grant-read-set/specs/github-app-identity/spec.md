## ADDED Requirements

### Requirement: The start check covers each set that the Service App mints
`SERVICE_PERMISSION_SETS` SHALL hold `ROW_TOKEN_PERMISSIONS` and each permission set that the Service App mints for the Service and for the cluster jobs. These sets include `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` of the init container `app-token` of the `roadmap-resolve` pod. `check_installation_grant()` SHALL compare the union of these sets with the grant of each installation. The tuple SHALL NOT hold `CONST_RENOVATE_GITHUB_APP_TOKEN_PERMISSIONS`, because the Renovate App mints that set.

#### Scenario: The read set of the resolve pod is in the check
- **WHEN** a test in `tests/github/test_service_app_grant.py` reads `SERVICE_PERMISSION_SETS`
- **THEN** the tuple holds 8 mappings: `ROW_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS` and `CONST_GITHUB_APP_PUBLISH_TOKEN_PERMISSIONS`, in that order
