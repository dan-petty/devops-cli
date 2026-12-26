# Proposal

## Why

`FailureLedger` sets the retry time of a job only in a failed round at the limit or past it. When a person lowers `service.max_failed_rounds`, an entry can be past the new limit with no retry time (#11774):

- The job stays suspended until its input changes, and it gets no probe round.
- No log line names the suspension.
- `devops_cli_service_job_suspended` gets no sample, so the alert `RoadmapServiceRowSuspended` stays quiet.

`roadmap-service-limits` contradicts itself for such an entry. One requirement gives each entry at the limit a `retry_after`, and another keeps an entry with none suspended.

## What Changes

- `FailureLedger.suspended` reads an entry with no retry time as not suspended, so the job runs one probe round.
- A failure of that round sets the retry time and the gauge, as for each round past the limit. It also writes the log line that suspends the job.
- The digest rule goes from the spec, `docs/CLUSTER.md` and the tests.

## Capabilities

### Modified Capabilities

- `roadmap-service-limits`: a job past a lowered limit runs one probe round.

## Impact

- Code: `src/devops_cli/roadmap/run.py`.
- After a person lowers the limit, each job past it costs one more round.

## Feasibility

A test over the fake store fails 4 rounds with the limit 6 and reads the entry with the limit 3. Before the change the job does not run and the entry has no retry time.

## Existing Tool Considered

The alternatives check of the issue found none. The change edits the ledger of the project.
