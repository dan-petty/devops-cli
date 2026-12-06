# Proposal: #8579

## Why

The working set of container `service` of the roadmap Service grows about 200 MiB each hour. At the 6Gi limit the kernel kills the pod, and the lanes lose their runs. The pod of v0.285.5 had 1,709 MiB at hour 1, 2,157 MiB at hour 2 and 2,315 MiB at hour 3.

The cause was measured on 2026-12-05 with `sys.remote_exec` (`mallinfo2` of glibc, `gc`) and `/proc/<pid>/smaps`, every 20 minutes for 3 hours. The thread arenas grew 623 MiB of the 669 MiB of growth. The free bytes in the arenas (`fordblks`) grew from 729 MiB to 1,386 MiB. The bytes in use (`uordblks`) grew from 282 MiB to 327 MiB. Python objects that `gc` tracks grew from 0.90 to 0.98 million. So the live data is flat and the free memory of the arenas grows.

`LaneWorker.start` starts one long-lived thread for each repository and lane: 144 threads named `service-worker-*`. glibc gives each new thread its own arena, up to 8 for each CPU. The container sees 16 CPUs, so the limit is 128 arenas. The free chunks of an arena serve only the threads of that arena, so each arena keeps its own peak. `malloc_trim(0)` gave back 9 MiB only.

## What Changes

- `k8s/devops/roadmap-service/deployment.yaml` sets `MALLOC_ARENA_MAX=2` in the `env` of container `service`. The comment above it gives the cause and links #8579 and #8211.
- The comment above `resources` in the same file and the memory text of `docs/CLUSTER.md` name #8579 in place of #4125 as the open flat check, and say that the arenas of the lane threads cause the growth. This is the reference update of #8480.
- The change keeps the `6Gi` limit and the `1536Mi` request. A cut waits for a quiet period with no OOM kill.

## Capabilities

- `roadmap-service-deployment`: MODIFIED requirement "The Service container has memory for the observed growth".

## Impact

- All lane threads share the free chunks of 2 arenas, so the working set follows the live data. The lanes run Python under the GIL, so 2 arenas add little lock contention.
- A rollout of the Deployment replaces the pod. Argo CD applies it after the merge.
- No source code changes, so no test is added (`docs/TESTING.md`: a manifest change gets no test, and no test asserts a manifest value). The proof is a validator and a live read after the rollout (task 2.1 and the pending steps of the tasks).

## Feasibility

The premise holds on `origin/main` at `12a671d90`:

- `git grep -n MALLOC_ARENA_MAX origin/main -- k8s src` finds nothing: the Deployment sets no arena cap.
- `LaneWorker.start` in `src/devops_cli/server/service.py` starts one thread for each repository and lane.
- `k8s/devops/roadmap-service/admissionpolicy.yaml` limits the plain env values of the runner Jobs only (`!variables.phases ||`). The Service Deployment is not a runner Job, so the new value is allowed.
- No open pull request and no other branch holds #8579.

## Existing Tool Considered

The glibc arena setting is the tool: `MALLOC_ARENA_MAX` (`M_ARENA_MAX` of mallopt(3), tunable `glibc.malloc.arena_max`). It is a setting of the C library in the image, so it needs no new code and no new package. `memray` and `tracemalloc` show live allocations, which stay flat, so they name no allocation site. jemalloc through `LD_PRELOAD` is the next step if the setting fails: it adds a package to the image, and the cost to build it is an image change plus a new check, so it is not part of this change.
