# Design

## Context

See `proposal.md` - Why. In the Service, `service_jobs` builds one lane partial for each of the 17 lanes of the default due table (`src/devops_cli/roadmap/run.py:1452`, `:2721-2732`). Each lane owns an `IncrementalListing` with its own snapshot store (`run.py:2728`), while the process holds one parsed `ListingSnapshot` for each repository in `_HELD` with a lock for each repository (`src/devops_cli/roadmap/stores/listing_snapshot.py:235-252`). In `IncrementalListing.read`, every lane that enters the incremental branch sends its own `read_issues(changed_listing(held.watermark))` request (`listing_snapshot.py:324`). `_keep` compares the new snapshot with the held snapshot and saves it only when it differs (`listing_snapshot.py:365-373`).

`service_jobs` already passes one `PollCache` to every lane (`run.py:2713`, `:2729`), but `PollCache` holds only the issue-events read (`run.py:1833-1848`). Each lane reads the poll time from `TriggerBatch.first_at` (`run.py:2565`). `ServiceManager._poll` computes `now` once and calls `enqueue_trigger` for every lane of the repository (`src/devops_cli/server/service.py:1214-1231`), but `RepoWorker.enqueue` calls `self.clock()` for each worker (`service.py:507-517`), so the lane batches can get different `first_at` values.

## Goals / Non-Goals

**Goals:**

- Give every lane woken by one poll the same `first_at` poll tick time.
- Send one issue-listing request for a repository in each poll tick when more than one lane reads the listing, and give the same result to every lane that reads it in that tick.
- Keep the existing shared parsed listing snapshot, the existing `PollCache` for issue events, each lane's own snapshot store, and the save-once rule for a changed snapshot.
- Count the one shared listing request under the `poll` row of `devops_cli_github_requests_total`.
- Send a new issue-listing request in each poll tick, with no reuse of an earlier tick's read.

**Non-Goals:**

- Change the hourly budget, the 90% warning alert, the alert rule or the poll interval.
- Change the GitHub transport or add a dependency.
- Change the issue-events sharing of `PollCache`.
- Change the per-lane snapshot files or the shared tier.

## Decisions

### D1: Give every lane of one poll the same tick time

`ServiceManager._poll` passes its single `now` to `enqueue_trigger`. `enqueue_trigger` accepts the time and gives the same time to each `RepoWorker.enqueue` that it wakes. `RepoWorker.enqueue` uses the given time for `_first_at` and `_last_at` instead of calling `self.clock()` for each lane. A lane that already has a pending batch keeps its earlier `_first_at`; its next round is not a poll-only round.

`run_due_jobs` already uses `batch.first_at` as `poll` (`run.py:2565`). With the same `first_at` on each lane, the lanes of one poll use the same `(repository, poll)` key for both the existing issue-events cache and the new issue-listing entry.

### D2: Extend PollCache with one listing read for each repository and poll tick

`PollCache` gets one issue-listing entry for each repository, keyed by the poll time. The entry holds the issues returned by the one `read_issues` call and the `started` time of the lane that made the call. A failed read is not stored. A later poll time replaces the entry for that repository, so the entry does not outlive one poll tick.

`run_due_jobs` binds the `polls` cache, the `poll` time and the round loop row for the current thread around the row execution, when `polls` is not `None`. A `ContextVar`, like `request_scope` in `src/devops_cli/github/request_scope.py:40-61`, gives each worker thread only its own round binding. `IncrementalListing.read` uses the binding when the cache has an entry for `(repo, poll)`, or fills the entry with the one read when it has none.

Each lane still runs its own merge and calls `_keep`. It applies its own `_left` set, merges the shared read with the held snapshot, and uses the cached `started` time. The lane that ran the read updates `_HELD.snapshot` and saves through its own `SnapshotStore` when the listing changed (`listing_snapshot.py:365-373`). A later lane in the same tick merges the same read with that same held snapshot and the same `started`, so `snapshot_of` gives an equal snapshot (`listing_snapshot.py:376-395`), `_keep` saves nothing, and a store with a shared tier still calls `refresh`. This keeps the drop rule of each lane and the existing shared-tier check.

The existing per-repository lock `_Held.lock` (`listing_snapshot.py:235-252`, `:309`) serializes the reads of one repository. The listing cache does not hold a process-wide lock over a GitHub request, so two repositories do not wait for each other, as the existing requirement in `openspec/specs/roadmap-intake-listing/spec.md` requires.

### D3: Count the shared listing request under the round loop row

`RepoWorker._execute_batch_round` names the round loop row with `request_scope(row=round_loop(batch.counts))` (`src/devops_cli/server/service.py:737`). `round_loop` returns `poll` for a poll-only batch and `webhook` for a batch with a webhook trigger (`service.py:179-185`). Each row runner then overrides the row label with its own row name (`src/devops_cli/roadmap/run.py:2451`).

The shared issue-listing read is a read of the round that more than one row uses. `run_due_jobs` derives the same loop row as `round_loop` from the batch triggers: `poll` when every trigger source is `poll`, else `webhook`. The lane that sends the shared read wraps that one request in `request_scope(row=<loop row>)`. A poll round therefore counts the one request under `row="poll"`, and a webhook round counts it under `row="webhook"`. Other requests of a row keep the row label, and no request counts as `other`, which keeps the requirement of `openspec/specs/github-api-metrics/spec.md`.

### D4: Keep the existing snapshot and document the behavior

Keep each lane's `SnapshotStore`, `snapshot_of`, `_keep` and the existing `_HELD` parsed snapshot. Keep the existing `PollCache.changes_since` behavior. Update `docs/roadmap/intake.md:126` and `docs/CLUSTER.md:54` to say that the lanes that read the issue listing in one poll tick share one issue-listing request, that the first lane saves a changed snapshot through its store, and that each poll tick sends a new request when a lane reads the listing.

## Rejected alternatives

- **Raise the hourly budget or the alert threshold.** The budget defaults to 500 requests (`src/devops_cli/config/settings.py:1861-1864`) and the warning alert fires above 0.9 of the recorded ratio (`k8s/devops/monitoring/prometheus-rules-values.yaml:279-280`). Raising either value hides the duplicate requests and lets the cost grow with each lane, while the duplicate request stays at `src/devops_cli/roadmap/stores/listing_snapshot.py:324`.
- **Increase the poll interval.** The interval defaults to 151 seconds (`src/devops_cli/config/defaults.py:1399`). A longer interval delays reconciliation for every row and does not remove the duplicate read of each lane in one tick (`listing_snapshot.py:324`).
- **Cache the listing for a whole poll interval or until a webhook.** A listing older than the current tick can hide a change that occurred after it was read. The snapshot watermark comes from the read time (`listing_snapshot.py:376-395`), and the cache of the issue events replaces its entry at the next poll (`run.py:1822-1824`). The requirement is one read for one poll tick and a new read in the next tick.
- **Reuse the HTTP cache or exchange the transport for GitHubKit.** ADR 0006 rejects GitHubKit as the transport (`docs/adr/0006-github-session-requests-go-through-gidgethub.md:28`), and the alternatives block in #10593 says it covers caching, retry and pagination but lacks the hourly budget alert, the per-service quota metric and the request cap. The changed-listing query also changes with the watermark, so an HTTP response cache does not remove the per-tick request.
- **Move the listing read to the start of every round.** A round with no row that reads the listing would then send a listing request. `tests/roadmap/test_roadmap_run_github_requests.py` asserts that a round with no due row reads only the issue events and no issue listing.
- **Serialize every repository on one cache lock during the listing read.** The existing requirement in `openspec/specs/roadmap-intake-listing/spec.md` requires two repositories to read at the same time. Use the existing per-repository lock and keep the cache lock only around the entry.

## Risks / Trade-offs

- A lane that already has a pending trigger keeps its earlier `first_at`. Its round carries another trigger and is not a poll-only round. The cache keys by poll time, so that round reads through its own key and the poll-only lanes still share their tick.
- A later lane in the tick applies its own `_left` set to the shared read. If that lane has a drop that the first lane does not, its result can differ from the first lane's result, but it still saves nothing; this keeps the existing per-lane drop contract.
- A failed listing read leaves no cache entry. The next lane or the next poll tick retries, and no partial listing is shared.
- The issue reports the alert quiet at the start of this run. This plan does not re-measure the live hourly ratio. The post-release agent check in the tasks confirms the alert after the new pod runs.

## Open Questions

None.
