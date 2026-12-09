# Design

## Decisions
- `_IN_PROCESS_JOBS` names the jobs whose units never have a Job: refine, intake and alternatives. `_classify_no_job` keeps their unit until `now > deadline`.
- A unit with no readable deadline is still freed at once, so no unit stays held for ever.
- The margin of 5 minutes stays for Jobs and pods only. A unit of the Service has no start delay to allow for.

## Rejected alternatives
- A registry of the units that this process holds. It frees an orphaned unit at once after a restart, but it adds state, and it fails with more than one Service replica.
- Skipping recovery for the three jobs. A unit that a stopped Service left behind would then stay held for ever.
