# Design

## Decisions

### 1. The copy is in the data folder
The volume `home` has the gVisor annotations already, and it also holds the cache of `uv`. So the templates need no new volume, and `uv` can link files from its cache.

### 2. Only the issue branch goes back
`publish` fetches the issue branch from the clone as git objects and reads `out/`. A forced fetch puts the branch in the clone on the claim, because a rebase of the run rewrites it. The virtual environment and the caches do not go back.

### 3. The branch goes back before the outcome is written
When the fetch fails after the run, the outcome is a stop with the error and the report of the agent. So no outcome says that a change is complete while its commits are missing.

### 4. A stop signal is an exception in the agent step
The default action of SIGTERM ends the process before the branch goes back. So the step uses `sigterm_raises` and exit code 75, as the fix-checks job does. The grace period of the pod is 120 s.

## Rejected alternatives

- **The runsc flag `file-access-mounts=exclusive`.** It changes each sandbox of the node, also those with volumes that another process writes.
- **One pod for the three phases, as in the stage job.** It puts `prepare` and `publish` in the sandbox and removes the retry of one step (ADR 0052).
- **The class `runc`.** It removes the sandbox around the commands of a model.
