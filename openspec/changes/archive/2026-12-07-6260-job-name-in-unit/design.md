# Design

## Decisions

### Pass the Job name where the Job is known

Each caller that reports the attempt of a Job already holds the Job name, so it passes it as `unit`. No new lookup and no new setting.

### The stage functions take the unit as a keyword

`emit_stage_results`, `log_stage_attempts` and `_log_attempts` take `unit` with the default `None`, so the Service path that runs a stage inline keeps `unit=-`. The stage Job passes its Job name from the setting `roadmap.stage.job`.

### Service-only jobs keep the hyphen

Refine, intake, alternatives, retitle and the others run in the Service process, so no Job name exists for them.

## Rejected alternatives

- Read the Job name from the pod environment in `log_job_result`. Rejected: the Service writes the implement and fix lines in its own pod, so the environment names the Service, not the Job.
- A new field for the Job name. Rejected: `unit` exists for it.
