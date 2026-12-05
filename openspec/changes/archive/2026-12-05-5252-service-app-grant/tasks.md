# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for the Service App grant check and start order.
  - Kind: behavior.
  - Verification: `$ uv run pytest -n 0 tests/github/test_service_app_grant.py`
- [x] 1.2 Implement `SERVICE_PERMISSION_SETS`, `required_installation_permissions`, and `check_installation_grant`, and call the check at Service start.
  - Kind: behavior.
  - Verification: `$ uv run pytest -n 0 tests/github/test_service_app_grant.py tests/server/test_server.py tests/roadmap/test_roadmap_run_service.py`

## 2. Verification

- [x] 2.1 Update docs if needed and pass static checks.
  - Kind: other.
  - Verification: `$ make lint`
