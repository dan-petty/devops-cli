# Design

## Decisions

- **One verdict line.** `publish` matches only `Premise verdict: false` in `## Feasibility`. A proposal with no verdict line is a `plan_defect` refusal, and the next run gets the finding. So the Feasibility prose of plan pull request #10228 alone returns no item and is not pushed.
- **Only an explicit claim is checked.** `publish` reads a number after `depends on`, `builds on`, `blocked by`, `waits for`, `assumes the build of`, `after #N merges`, `tracker` or `tracked in`, before `tracks`, or in a `## Dependencies` section that does not start with `None`.
- **A completed issue is a fault only where the plan says that it still tracks work** (`tracked in`, `#N tracks`). `the tracker #772` names a finished parent, which is history.
- **The next run gets the findings.** `prepare` reads `stage.failed_detail` of the item when the class is `plan_defect` and the body did not change.

## Rejected alternatives

- **A missing line judged as `holds`.** A plan that finds its premise false and omits the line is then pushed, which #10318 forbids.
- **A model call that reads the claims.** `publish` holds the App key and no model key.
