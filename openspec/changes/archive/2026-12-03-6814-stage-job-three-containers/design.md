# Design

## Decisions

- Reuse the three-container shape of `devops-cli-runner`: the same container names, volumes, mounts and key placement, so `build_job`, `phase_containers`, `pod_end` and `log_tail` need no change for the Job. The policy `phases` variable no longer excludes a stage Job.
- `agent` keeps the one pinned size of the old stage container, so the sizes of the stage Job stay the ones that ran in production. `prepare` and `publish` take the small row of the runner template (250m and 512 Mi requested, 1 CPU and 2 Gi at most).
- The one-container stage shape passes on `UPDATE` only (as the one-container runner shape did before it was refused on an update), so the Service can still patch or delete a Job that the old template made.
- The result lines of the stage Job go on from the containers `prepare` and `publish`, which the Loki selectors now select. A runner Job writes no such line (the Service logs it), so no line counts twice.

## Rejected alternatives

- Run `--phase all` in the one container and relax `_refuse_credentials`: the agent has a shell, so it would run beside the App key.
- A second policy for stage Jobs: it copies each rule of the runner policy and drifts from it.
- Move the result line of the stage Job to the Service: a larger change, and the Job already writes the line.

## Risks

- A mistake in the policy refuses each stage Job. Server-side dry run and the recovered checks passed, and a live Job after the sync is the last proof (task 3.1).
- Argo CD syncs the policy before the CronJob, so the first create after the policy refuses one container. The next round of the Service creates the Job from the new template.
