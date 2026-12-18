# Proposal

## Why

Warning alert `RoadmapServiceGitHubRequestsHigh` fired on 2026-12-18 at 98.98% of the hourly GitHub request budget of the roadmap Service (#10593). The alert is quiet now, but the cause remains.

Cause: each lane of a repository that reads the issue listing sends its own changed-listing request in the same Service poll tick.

The Service runs 17 lanes for a repository by default (`src/devops_cli/roadmap/run.py:1452` and `:2721-2732`). Each lane opens its own `IncrementalListing` and its own snapshot store (`:2728`), so each lane that reaches the incremental branch sends `read_issues(changed_listing(held.watermark))` (`src/devops_cli/roadmap/stores/listing_snapshot.py:324`). The lanes share one parsed snapshot in the process and one `PollCache` for issue events (`src/devops_cli/roadmap/run.py:1833-1848`, `:2713`, `:2729`), but the listing request is not shared. One repository poll tick can therefore send a listing request for each lane that reads it.

## What Changes

- The Service gives every lane woken by one poll the same poll tick time as the `first_at` of its `TriggerBatch`. The time comes from one clock read for the repository poll, not one clock read for each worker.
- `PollCache` holds one issue-listing read for each repository and poll tick. The lane that first reads the listing in a tick sends one GitHub request, merges it with the existing shared parsed listing snapshot, and saves a changed snapshot through its own store. Each other lane that reads the listing in that tick receives the same result, applies its own drop set, and saves nothing.
- The one shared listing request counts once under the `poll` row of `devops_cli_github_requests_total`. A new poll tick sends a new listing request when a lane reads the listing.
- The change keeps the existing shared parsed listing snapshot, the existing `PollCache` for issue events, the hourly budget and its limit, the 90% warning alert, and the poll interval.
- The Service behavior and its `devops_cli_github_requests_total` label change, so the change carries a spec delta for `roadmap-service-lanes` and `roadmap-intake-listing`.
- Update `docs/roadmap/intake.md` and `docs/CLUSTER.md` to describe the shared listing request in one poll tick.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-lanes`: one poll tick gives every lane one tick time, shares one issue-listing read for a repository, counts that read once under the `poll` row, and sends a new listing request in each poll tick.
- `roadmap-intake-listing`: a shared listing read in one poll tick saves a changed snapshot once, through the store of the lane that first reads the change, and saves nothing in later lanes of that tick.

## Impact

- Source: `src/devops_cli/server/service.py`, `src/devops_cli/roadmap/run.py`, `src/devops_cli/roadmap/stores/listing_snapshot.py`.
- Tests: `tests/server/test_server_service.py`, `tests/roadmap/test_roadmap_run_github_requests.py`, `tests/roadmap/test_roadmap_run_lanes.py`, `tests/roadmap/stores/test_listing_snapshot.py`.
- Documents: `docs/roadmap/intake.md`, `docs/CLUSTER.md`.
- No change to `k8s/devops/monitoring/prometheus-rules-values.yaml`, `src/devops_cli/config/settings.py`, the hourly budget, the poll interval, or the GitHub transport. No new dependency, setting, manifest or egress.

## Feasibility

**Premise verdict:** holds

- The alert and the budget are defined at `k8s/devops/monitoring/prometheus-rules-values.yaml:279-286` and `src/devops_cli/config/settings.py:1861-1864`. The issue reports 98.98% of the hourly budget on 2026-12-18 (#10593). The run says the alert was not firing when it started; this checkout has no cluster or Prometheus credential, so this plan does not re-measure the live ratio.
- The cause is present in this checkout. `IncrementalListing.read` holds the per-repository lock and then calls `read_issues(changed_listing(held.watermark))` for each lane read (`src/devops_cli/roadmap/stores/listing_snapshot.py:309-324`). It has no per-poll cache, so two lanes of one repository in one tick send two changed-listing requests. `_keep` saves a changed snapshot through the calling lane's store (`listing_snapshot.py:365-373`).
- `service_jobs` creates one `PollCache` and passes it to every lane (`src/devops_cli/roadmap/run.py:2713`, `:2729`), but `PollCache` holds only issue events (`run.py:1833-1848`).
- `ServiceManager._poll` computes `now` once and calls `enqueue_trigger` for every lane (`src/devops_cli/server/service.py:1214-1231`). `RepoWorker.enqueue` calls `self.clock()` for each worker (`service.py:507-517`), so the lanes can get different `first_at` values for one poll.
- The default due table has 18 rows and 17 lanes: `uv run python -c "from devops_cli.roadmap.run import DEFAULT_DUE_TABLE, service_lanes; print(len(DEFAULT_DUE_TABLE), len(service_lanes()))"` prints `18 17`.
- No merged change names `RoadmapServiceGitHubRequestsHigh` (the run's merged-change list is empty). The alert can fire again while the cause stays.
- One pull request; no dependency.

## Existing Tool Considered

GitHubKit (`https://deps.dev/pypi/githubkit`, MIT) has the verdict `rejected` by ADR 0006 (`docs/adr/0006-github-session-requests-go-through-gidgethub.md:28`). The alternatives block in #10593 says GitHubKit covers built-in HTTP response caching, automatic retry and REST/GraphQL pagination, and lacks an hourly request budget alert, a per-service quota metric and a cap on total requests per hour. ADR 0006 rejects GitHubKit as the GitHub transport because its models, retry and rate-limit handling compete with the existing `gidgethub` session and the request ledger. This change keeps that transport and reuses the existing `PollCache` and shared listing snapshot. No open tool covers sharing one internal listing read across the lanes of one poll tick. Cost to build and test this change: about 30,000 tokens; to keep and fix it: about 2,000 tokens each month; elapsed time: about 1 day. Internal code deleted: none.
