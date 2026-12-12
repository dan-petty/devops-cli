# Design

## Decisions
- Move the whole state read to a thread, not only `retire_lane_state`. The read of the ledger also uses the volume, and the rows must start after it, as they do now. This is option 1 of the issue.
- Check the stop event again after the read. A SIGTERM that comes while the thread runs must not start the workers of a pod that drains.
- The error path stays: an error of the read gives `rows_start_failed` and ends the task. `asyncio.to_thread` re-raises the error in the coroutine.
- The test asks `asyncio.get_running_loop()` inside the read. It raises in a worker thread and not on the loop, so the test needs no thread name.

## Rejected alternatives
- Remove the retired clones after the rows start (option 2 of the issue): the ledger read also blocks, and the order of the rows would change.
- Rename the retired directories and remove them later (option 3): it adds a trash directory and a second removal path for the same gain.
- A longer liveness probe or a startup probe: the block comes at the Lease take, not at the start of the container.
