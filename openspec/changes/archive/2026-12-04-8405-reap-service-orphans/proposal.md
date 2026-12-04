# Proposal: #8405

## Why

The Service pod fills its process limit (`podPidsLimit` 4096) with zombies, and then no fork works and each job of each repository fails until the pod restarts (#8405). On 2026-12-04 the pod reached the limit about 8 hours after its start. `devops` is PID 1 of the containers of the Service and MCP server images, and Python reaps no orphan. #8059 fixed the same failure in the runner image (#8054).

## What Changes

- The `service-deps` stage installs `tini`, and the `service` and `mcp-server` stages start `devops` under it. `tini` is then PID 1 of each container of these images and reaps the orphans.
- The smoke action runs the orphan check of the runner image as its own step for each image that has an entrypoint: `service`, `runner` and `mcp-server`.
- The rule group `roadmap-service` gets the warning alert `DevopsPodProcessesNearLimit`. It fires when the tasks of a pod of namespace `devops` stay above 50% of the process limit of the pod for 15 minutes.
- The entrypoint of an image and an alert rule are observable, so the change has spec deltas.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-deployment`: the Service image reaps the orphans of a command.
- `mcp-server-image`: the MCP server image reaps the orphans of a command.
- `roadmap-service-alerts`: the process alert warns before the pod limit, and a selector of the group can read the cAdvisor series of a pod of namespace `devops`.

## Impact

- `deployment/roadmap-service` and `deployment/mcp-server`. Both set only `args`, so the new entrypoint applies to them.
- The Argo WorkflowTemplates `devops-cli-noop`, `rag-ingest` and `roadmap-resolve` set `command: [devops]` on the Service image. They do not use the entrypoint and keep their behavior. Each step ends after one command.
- A SIGTERM now reaches `devops` as a child of `tini`. The Service drains and waits for the last scrape as before, because uvicorn runs its lifespan to the end before it sends SIGTERM again. That second signal now ends the process after the telemetry export, and the `atexit` hooks do not run. When `devops` was PID 1, the kernel dropped it.

## Feasibility

- The latest comment of #8405 counts 162 `Z git` and 3 `Z gh` processes with parent PID 1 in the Service container, 20 minutes after its start, and 167 five minutes later. PID 1 is `/app/.venv/bin/python /app/.venv/bin/devops serve --service`.
- `container_threads` of the pod cgroup (empty `container` and `image` labels) of the Service pods rose by about 480 each hour and reached 4096 on 2026-11-29 and on 2026-12-04. `container_threads_max` of the same series is 4096, the limit of the pod.
- `Dockerfile` sets `ENTRYPOINT ["devops"]` in the stages `service` and `mcp-server`. `k8s/devops/roadmap-service/deployment.yaml` and `k8s/devops/mcp-server/deployment.yaml` set `args` and no `command`.
- The orphan check of the smoke action fails on the `service` and `mcp-server` images of the unchanged `Dockerfile` and passes on the changed images.

## Existing Tool Considered

`tini` (MIT, Debian package), the init of `docker run --init`, as in #8059. `shareProcessNamespace` makes the pause process reap, but the admission policy of `k8s/devops/roadmap-service` refuses it. A reaper in Python is new code for a solved problem. The change deletes no internal code.
