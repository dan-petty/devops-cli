# Collect the orphans of the implement agent

## Why

The agent container of an implement Workflow fills the process limit of its pod with zombie processes. At 4096 tasks no process or thread can start, the agent step fails, and the work of the agent is lost (#11329). On 2026-12-24 the pod of #11289 went from 68 to 4081 tasks in 8 minutes. Two pods of #10409 had the same fault.

Git starts a detached maintenance process after each commit, and the tests of this repository make many commits. PID 1 of an Argo step is `argoexec emissary`, which collects at most one ended process each second (`osspecific.Wait` of v4.1.8). `tini` is PID 1 only when the entrypoint of the image runs (#8054), and the template sets its own command.

## What Changes

- The container of the template `agent` in `workflowtemplate-roadmap-implement.yaml` starts with `tini -s -- devops`. The option `-s` makes `tini` a subreaper, so the kernel gives it each orphan.
- A manifest test holds the command.
- The alert text of `DevopsPodProcessesNearLimit` in `docs/CLUSTER.md` names the case of an Argo Workflow.

## Capabilities

### Modified Capabilities

- `roadmap-implement-runner`: the implement agent collects the orphans of a command in an Argo step.

## Impact

The image does not change, because `tini` is in it. `tini` gives a signal to its child and ends with the exit code of its child, so the retry of exit code 75 and the stop at a deadline work as before. The steps `prepare` and `publish` and the other Workflows stay below 660 tasks and do not change.

## Existing Tool Considered

`tini` (MIT) is the tool, with its option for a parent that is not PID 1. A home-made subreaper in `devops` costs about 60 lines and their tests, and must not take the exit code of a child from `subprocess`.
