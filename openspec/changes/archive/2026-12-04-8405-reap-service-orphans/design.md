# Design

## Decisions

- `tini` comes from the Debian package archive in stage `service-deps`, which both `service` and `mcp-server` build from. The entrypoint of each of the two stages is `tini -- devops`.
- The orphan check is one step of the smoke action for each target with an entrypoint, not a line in each case. It runs the first program of the entrypoint of the built image with a command that leaves an orphan, so it tests the behavior and not the text of the entrypoint.
- The alert reads the cAdvisor series of the pod cgroup. The kubelet sets the limit on the pod cgroup, and that series counts each task of the pod. A sum of the container series counts each task two times. The `container_threads_max` of the pod cgroup is the limit, so the rule holds no copy of 4096. A node with no limit gives 0, and the rule removes that series.
- 50% for 15 minutes. At the rate of 2026-12-04 the rule fires about 4 hours before the limit. In the 2 days after #8059, the other pods of the namespace used at most 560 tasks, 14% of the limit.
- The alert is in the group `roadmap-service`, which also holds the alerts of the stage, fix-checks and implement Jobs of the Service. It watches each pod of the namespace, because the runner Jobs had the same failure (#8054).

## Rejected alternatives

- A higher `podPidsLimit`: zombies still grow with each command.
- `shareProcessNamespace`: the admission policy refuses it, and each container would see the processes of the others.
- A reaper thread in the Service: it is new code for the work of an init, and it would race `subprocess` for the exit status of its own children.
- `catatonit`: it is licensed under the GPL, and `tini` fits the need.
- `predict_linear` over the task count: a fixed ratio is easier to read, and it fires early enough at the observed rate.
