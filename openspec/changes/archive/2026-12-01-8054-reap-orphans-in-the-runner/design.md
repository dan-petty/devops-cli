# Design

## Decisions

- `tini` comes from the Debian package archive in stage `runner-deps`, and the entrypoint of stage `runner` is `tini -- devops`. Each step and CronJob of the runner image uses the entrypoint, so one change covers them.
- The smoke check runs the first program of the entrypoint of the built image with a command that leaves an orphan. It tests the behavior, not the text of the entrypoint.

## Rejected alternatives

- Git `index.threads=1`: it hides one symptom. After the limit, no program starts, `ruff` and `/bin/sh` included.
- A higher `podPidsLimit`: zombies still grow with each command.
- `shareProcessNamespace`: each container would see the processes of the others, and the admission policy refuses it.
- `catatonit`: it is licensed under the GPL, and `tini` fits the need.
