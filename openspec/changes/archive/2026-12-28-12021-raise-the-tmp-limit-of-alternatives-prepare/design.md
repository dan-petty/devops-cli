# Design

## Decisions
Set the limit to 1Gi, the value of the volume `prepare-tmp` in WorkflowTemplate `stage`. The files of a shallow clone of `dan-petty/devops-cli` grew from 133 MiB on 2026-12-14 to 167 MiB on 2026-12-28 and its folders from 10,238 to 13,133. That is about 3 MiB each day, so 1Gi has room for more than six months.

## Rejected alternatives
- **Set the limit to 512Mi.** Rejected: at 3 MiB each day the clone is above this value in about three months.
- **Set no limit.** Rejected: a clone could then use the disk of the node up to the 10Gi of LimitRange `scratch-disk`. Each other volume of this template has a limit.
- **Clone into the volume `run`.** Rejected: `run` has a limit of 512Mi, and container `agent` mounts it. The agent reads only `work/input.json` and has no need of the clone.
