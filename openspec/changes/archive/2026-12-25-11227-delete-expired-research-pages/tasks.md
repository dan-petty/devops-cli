# Tasks

## 1. Delete the expired pages

- [x] 1.1 Add the failing tests for the delete, the daily repeat, an unavailable Qdrant and the wiring of `devops serve --service`
  - Verification: `$ uv run pytest -n 0 tests/server/test_service_research_expiry.py`
- [x] 1.2 Add `expire_research_pages` and run it as a periodic step of `ServiceManager`
  - Verification: `$ uv run pytest -n 0 tests/server/test_service_research_expiry.py tests/server/test_service_job_probe.py`

## 2. Documents

- [x] 2.1 Describe the step in `docs/CLUSTER.md`
  - Verification: `$ uv run pre-commit run rumdl-check --all-files`

## Workflow follow-up

- Pending an agent: after the release, read the log line `Deleted the expired pages of the research collection` of `deployment/roadmap-service`. After 2027-01-14, when the first page expires, count the points of `devops_research` whose `expiry` is in the past. The count is 0.
