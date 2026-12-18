# Tasks

## 1. Give every lane of a poll one tick time

Kind: behavior. Reads: `src/devops_cli/server/service.py`, `tests/server/test_server_service.py`. Changes: `src/devops_cli/server/service.py`, `tests/server/test_server_service.py`.

- [ ] 1.1 Write the failing test first in `tests/server/test_server_service.py`. Build a `ServiceManager` with two lanes of one repository and a clock that returns a later time on each call. Run one `_poll()` tick, wait for both worker rounds, and assert that both `TriggerBatch.first_at` values equal the one poll tick time. On the base the two lanes call `clock()` separately in `RepoWorker.enqueue` (`src/devops_cli/server/service.py:507-517`) and get different `first_at` values, so the test fails.
  - Verification: `$ uv run pytest -n 4 tests/server/test_server_service.py` (fails before 1.2, passes after)
- [ ] 1.2 Make `RepoWorker.enqueue` take the trigger time from its caller, and make `ServiceManager.enqueue_trigger` give one time to every lane it wakes. `_poll` SHALL pass its single `now` to `enqueue_trigger`. Keep `_first_at` unchanged when a lane already has a pending batch, so an earlier pending trigger keeps its original time. Do not change the webhook routing or the poll interval.
  - Verification: `$ uv run pytest -n 4 tests/server/test_server_service.py`
  - Verification: `$ uv run ruff check src/devops_cli/server/service.py tests/server/test_server_service.py`
  - Verification: `$ uv run mypy src/devops_cli/server/service.py`

## 2. Share one issue-listing request per poll tick

Kind: behavior. Reads: `src/devops_cli/roadmap/stores/listing_snapshot.py`, `src/devops_cli/roadmap/run.py`, `tests/roadmap/test_roadmap_run_github_requests.py`, `tests/roadmap/test_roadmap_run_lanes.py`, `tests/roadmap/stores/test_listing_snapshot.py`. Changes: `src/devops_cli/roadmap/stores/listing_snapshot.py`, `src/devops_cli/roadmap/run.py`, `tests/roadmap/test_roadmap_run_github_requests.py`, `tests/roadmap/test_roadmap_run_lanes.py`, `tests/roadmap/stores/test_listing_snapshot.py`.

- [ ] 2.1 Write the failing tests first. In `tests/roadmap/test_roadmap_run_lanes.py`, build the lanes with `service_jobs` over `GitHubFake` and assert that every lane gets the same `PollCache`, that two lanes that read one repository share one parsed listing snapshot, and that two lanes of one poll tick send one `repos/<repo>/issues?...` request and receive the same listing. In `tests/roadmap/stores/test_listing_snapshot.py`, add a direct `IncrementalListing` test with two `CountingStore` instances: a listing change between two poll ticks makes the first lane save the new snapshot once, the second lane save nothing, and both lanes receive the new listing. In `tests/roadmap/test_roadmap_run_github_requests.py`, assert that the next poll tick sends one new issue-listing request, and that `devops_cli_github_requests_total` with `row="poll"` increases by one for all lanes of one poll tick, not by the number of lanes; use the `otlp` fixture with `GITHUB_REQUESTS_TOTAL.name` or the request-scope seam that `tests/roadmap/test_roadmap_run_request_rows.py` uses. On the base each lane calls `read_issues` (`src/devops_cli/roadmap/stores/listing_snapshot.py:324`), so these tests fail.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_github_requests.py tests/roadmap/test_roadmap_run_lanes.py tests/roadmap/stores/test_listing_snapshot.py` (fails before 2.2, passes after)
- [ ] 2.2 Extend `PollCache` in `src/devops_cli/roadmap/run.py` with one issue-listing entry for each repository, keyed by the poll time. The entry SHALL hold the issues returned by the one `read_issues` call and the `started` time of the lane that sent it, and SHALL be replaced at the next poll time. Do not cache an exception. Bind the cache, poll time and round loop row for the current thread in `run_due_jobs` when `polls` is not `None`, through a `ContextVar` as `request_scope` does. In `src/devops_cli/roadmap/stores/listing_snapshot.py`, make `IncrementalListing.read` read through the bound cache: each lane still applies its own `_left` set, merges with the held snapshot using the cached `started` time, and calls `_keep`, so the first lane saves a changed snapshot through its own store and a later lane in the same tick sees an equal snapshot and saves nothing. Wrap the one shared listing request in `request_scope(row=<round loop row>)` so a poll round counts it once under `row="poll"` and a webhook round under `row="webhook"`. Keep the existing `_HELD` per-repository lock and `PollCache.changes_since` behavior. Update the module docstrings that describe the shared listing.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_github_requests.py tests/roadmap/test_roadmap_run_lanes.py tests/roadmap/stores/test_listing_snapshot.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/run.py src/devops_cli/roadmap/stores/listing_snapshot.py tests/roadmap/test_roadmap_run_github_requests.py tests/roadmap/test_roadmap_run_lanes.py tests/roadmap/stores/test_listing_snapshot.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/run.py src/devops_cli/roadmap/stores/listing_snapshot.py`

## 3. Document the shared listing request

Kind: documents. Reads: `docs/roadmap/intake.md`, `docs/CLUSTER.md`. Changes: `docs/roadmap/intake.md`, `docs/CLUSTER.md`.

- [ ] 3.1 In `docs/roadmap/intake.md:126` and `docs/CLUSTER.md:54`, add that the lanes that read the issue listing in one poll tick share one issue-listing request, that the first lane saves a changed snapshot through its store and each later lane saves nothing, and that each poll tick sends a new listing request when a lane reads it. Write the prose in ASD-STE100. Do not change the alert, the budget or the poll interval.
  - Verification: `$ uv run devops docs check`

## 4. Integration checks

Kind: other. Reads: `openspec/changes/10593-warning-alert-roadmapservicegithubrequestshigh/.openspec.yaml`. Changes: none.

- [ ] 4.1 Run the targeted tests, the repository lint target, and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_github_requests.py tests/roadmap/test_roadmap_run_lanes.py tests/roadmap/stores/test_listing_snapshot.py tests/server/test_server_service.py`
  - Verification: `$ make lint`
  - Verification: `$ uv run devops openspec validate 10593-warning-alert-roadmapservicegithubrequestshigh --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10593-warning-alert-roadmapservicegithubrequestshigh` after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change is deployed, at the earliest 1 hour after the new Service pod runs and at the latest at the end of the monitoring data retention window, run `uv run devops prometheus query 'ALERTS{alertname="RoadmapServiceGitHubRequestsHigh",alertstate="firing"}'` and post in one comment on #10593 that the command returned no series for `RoadmapServiceGitHubRequestsHigh`.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
