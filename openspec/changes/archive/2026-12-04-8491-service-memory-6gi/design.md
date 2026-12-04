# Design

## Decisions

- Raise the limit to `6Gi`, double the old value. Doubling gives room for the growth that the open issues (#8480, #8213, #7899) still describe, and it stops the kills at once.
- Raise the request to `1536Mi`, double the old value. The request is the share that the scheduler counts, and it stays far below the limit, so the pod stays Burstable.
- Keep the floor of the spec (460 MiB plus 10 hours at 150 MiB each hour) and keep the alert `RoadmapServiceMemoryNearLimit` as the early warning.
- A cut of the limit waits for a quiet period with no OOM kill, and it is its own change.

## Rejected alternatives

- Raise only the limit: a request that is far below the working set lets the scheduler place the pod on a node with no room for it.
- Add an autoscaler: a new controller for a stopgap.
- Wait for the fixes of the growth: the kills continue until then.
