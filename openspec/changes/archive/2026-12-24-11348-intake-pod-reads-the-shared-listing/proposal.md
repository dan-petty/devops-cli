# The intake pod reads through the shared listing

## Why

Each run of `devops roadmap step intake` reads every issue of the repository from GitHub: 114 requests for devops-cli (#11348). On 2026-12-24 the intake pods sent 1,796 `GET` requests with status 200 in one hour, 30 percent of all GitHub requests of the Service. The requests of all jobs fill the hourly window of 4,000. Each job then waits, and 24 sweeps ended at their deadline in 27 hours.

`devops roadmap intake` starts from the shared snapshot of the listing (#4448, #4668). #10248 moved intake to a pod that runs `devops roadmap step intake`, and that command opens its store with no listing. #11121 wrote this gap into the specification as a description of the code, with no reason for it.

## What Changes

- `devops roadmap step intake` opens its store with `intake_listing()`.
- The specification and `docs/roadmap/intake.md` say that the step starts from the shared copy.

## Capabilities

### Modified Capabilities

- `roadmap-intake-listing`: the intake step reads through the snapshot.

## Impact

The pod has the password, the label and the network access of the shared tier, because its template sets them. The pod of `stage` has the same limits (1 CPU, 2 GiB) and took the shared copy in each of its 18 reads in 6 hours. When there is no fit shared copy, or Valkey does not answer, a pass reads the whole listing as before.

## Existing Tool Considered

The change uses the shared snapshot that the project has. It adds one argument and no new code path.
