# Proposal: #8054

## Why

The agent container of an implement Job fills the process limit of its pod (`podPidsLimit` 4096) with zombies, and then no command starts. On 2026-12-01 two Jobs reached 4095 tasks (#5217, #7986). The Job of #5217 stopped after 46 million input tokens with `OS can't spawn worker thread` and `Cannot fork`.

## What Changes

- The runner image starts `devops` under `tini`, which is then PID 1 of each runner container and reaps the orphans.
- The smoke check of the runner image fails when PID 1 leaves an orphan as a zombie.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-runner`: the runner reaps the orphans of a command.

## Impact

- Each Job and CronJob that runs the entrypoint of the runner image.
- A SIGTERM now reaches `devops` as a child of `tini`: a command with no handler ends at once. As PID 1 it ignored the signal until SIGKILL.

## Feasibility

- `ENTRYPOINT ["devops"]` made `devops` PID 1, and no Job or CronJob of the runner image sets `command`.
- On the node of the #5217 pod, `node_processes_state{state="Z"}` rose from 16 to 4078 during the Job and fell to 3 when the pod ended. `container_threads` of its agent container rose from 21 to 4095.
- In a Debian trixie container, an orphan under a Python PID 1 stays in state `Z`. Under `tini` it is gone.

## Existing Tool Considered

`tini` (MIT, Debian package), the init of `docker run --init`. `shareProcessNamespace` makes the pause process reap, but the admission policy of the runner Jobs refuses it. A reaper in Python is new code for a solved problem.
