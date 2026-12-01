# Design

## Decisions

- The check-out of a stage Job is a rule of the shared judge (`_Judge.judge`), so the Service and the
  runner Job read one fact. The rows `watch` and `open` already treat `stage.job` as a live unit.
- The round calls `plan_implement` with the item number right before the create. It reuses each rule
  of the selection and reads the item from GitHub (`fresh=True`).
- The row `watch` reads the item again right before `mark_ready`. Its rule that a live unit holds a
  pull request (`due_steps`) read the items at the start of the round.
- A Job can still find a change that comes after the create. `publish`, the phase that writes how a
  run ended, records `skipped` for the Job that the record names.
- The report of a `skipped` Job writes no attempt. The Service sets the Status back from In Progress,
  because the Status sweep writes only from Ready or Planned (`status_sync.owns_status`), and the
  judge takes an item In Progress only while its record names an unreported Job.
- Three such Jobs in a row are free, as three evictions of a stage Job are
  (`CONST_ROADMAP_STAGE_FREE_EVICTIONS`). Without a limit, a Job that always disagrees with the
  Service, for example on another release, would run again in each round with no sign of it.

## Rejected alternatives

- List the stage Jobs of the cluster in the implement round (`stage_jobs_selector`). The runner Job
  holds no token of the cluster API, so it could not use the same rule. The record holds the
  check-out from before the create to the check-in (`stage_submit._submit`).
- Judge again after the claim. A left-out item then costs two writes of its issue, and
  `service_release` must restore four marks that `_create` replaced.
- Record the result `yielded`. `ImplementResult` says that an agent or a person claimed the item.
- Record a stop of class `head_moved`. A stop still counts a failed attempt
  (`_emit_implement_metrics`).
- Count each skip in `devops_cli_service_implement_jobs_total`. The pipeline dashboard divides the
  `succeeded` series by all series (`k8s/devops/dashboards/roadmap-pipeline.json:172`), so each skip
  would lower the success ratio.
