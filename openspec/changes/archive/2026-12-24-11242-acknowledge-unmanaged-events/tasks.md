# Tasks

## 1. Acknowledge the event

- [x] 1.1 Add `test_an_event_of_an_unmanaged_repository_is_acknowledged_and_starts_nothing` to `tests/server/test_server_service.py`. It fails before task 1.2 with status 403.
- [x] 1.2 Return `_acknowledged("unmanaged_repository", ...)` in `_authenticated_payload`, and correct `docs/CLUSTER.md`.
  Verification: `$ uv run pytest -n 0 tests/server/test_server_service.py -k "unmanaged or authentication_rejections"`

## 2. Archive the change

- [x] 2.1 Archive the change in the last commit of the pull request.
  Verification: `$ grep -n 'unmanaged_repository' openspec/specs/roadmap-service-webhooks/spec.md`

## Workflow follow-up

- Pending an agent: 24 hours after the release, compare `devops_cli_service_webhook_unresolved_deliveries` and the write requests of `redeliver` with the values of 2026-12-24 (1002 deliveries, 1118 requests in 6 hours), and post the result on #11242.
