# Proposal: #9422

## Why
A new pod of the Service reads the state of the rows when it takes the Lease `roadmap-service-rows`. The read removes the clone of each lane that the Service does not run, with `shutil.rmtree`, on the event loop. The state volume is NFS, so each file removal is one call. On 2026-12-11 the removal of about 38,000 files blocked the loop for about 38 s. `/healthz` and `/readyz` did not answer, the kubelet restarted the container, and no pod was ready for about 5.5 minutes.

## What Changes
`_hold_rows` runs the state read in a worker thread (`asyncio.to_thread`). The rows start on the event loop after the read returns. A stop that comes while the read runs also stops the start of the rows.

## Capabilities
Modified: `roadmap-service-deployment`, requirement "One pod of the Service holds the rows".

## Impact
The probes answer while the pod reads its state. The rows start at the same point as before: after the read, and not before. No setting, manifest or dependency changes.

## Feasibility
`src/devops_cli/server/service.py` called `self._read_state()` on the loop, and `read_row_state` of `commands/serve.py` calls `retire_lane_state`, which calls `shutil.rmtree`. The test of this change failed on the base: the read ran on the event loop, and `/healthz` waited for it.

## Existing Tool Considered
`asyncio.to_thread` of the standard library runs a blocking call in a worker thread and re-raises its error. The change writes no helper.
