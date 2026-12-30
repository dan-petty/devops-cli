# Spec Delta

## REMOVED Requirements

### Requirement: ADR 0059 records the incident set
**Reason**: The requirement states a line of a decision record and the test that repeats its words. No program reads the line, and a different permission set did not make the test fail.
**Migration**: `tests/github/test_incident_token_permissions.py` and `tests/github/test_service_app_grant.py` check the permission set. `tests/invariants/test_adr_records.py` keeps the check of the `body-hash` of each record.
