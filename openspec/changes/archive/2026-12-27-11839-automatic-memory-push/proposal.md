# Proposal: #11839

## Why

`devops brain memory push` (#9696) sends the local memory notes when a person or an agent runs it. A note that nobody pushes stays on its machine. The design of #9643 (decisions 6 and 7) wants a push at the start of the stdio server, and three counts in `devops brain status`, so that a failed push and an unrecorded decision do not stay hidden.

## What Changes

- New setting `roadmap.brain.memory_push`, false by default. When a person sets it to true, a start of the stdio MCP server starts a detached push, at most one time in 15 minutes for each repository. It starts one only from the checkout of the last push that did not fail, so the first push is one by hand. The config file of a cloned repository cannot turn it on or name its target, and a private rule file that git tracks and that the user did not name by an absolute path stops it.
- New option `--max-seconds` of `devops brain memory push`. The push that the server starts uses 50. It sends no record after that time, and the next push sends the rest. Without the option, a push has no limit.
- Each push leaves a record of its time, outcome, cause and counts in the state folder. `devops brain status` prints it, with the number of records in the quarantine and the number of the active decision entries of the client that no docs line records.
- `devops brain list --own-ids` also gives the kind of an entry, and whether a docs line records it.
- Cadence F of `docs/ROUTINE_TASKS.md` reads the number of the claims from `devops brain status`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/memory`: the start of the push with the stdio server, its limit, and the record of the last push.
- `project-brain/service`: the row of `--own-ids`, and the status of the push.

## Impact

With the default setting, a start of the server starts no process, writes no file and reads no note. When the setting is true, the notes of a checkout leave the workstation with no command of a person, each one after the local gate and as private. `SECURITY.md` says so. `devops brain status` sends one more read to the endpoint. With an endpoint of an older release, the number of the unrecorded decisions is `unknown`. No key or right of the store changes. The change fits one pull request.

The hooks of the harnesses are not in this change (#9697).

## Feasibility

- A real run: the server with a closed standard input, 30 invented notes, and the app of the endpoint on a loopback address with 2 seconds for each write. The server ended at once and wrote 0 bytes to its standard output. The push ran on with parent process 1 and `/dev/null` for its three streams, and it ended as `stopped` with 24 notes sent and 6 that wait. A second start in the same minute started no push.
- `src/devops_cli/devcontainer/agent_state_backup.py` starts a daily backup in the same way (`spawn_detached`, `filelock`, a record that says "unfinished" before the work starts), and it is in use.

## Existing Tool Considered

`filelock` (a dependency) gives the lock and `spawn_detached` starts the process. A systemd timer or cron would run with no harness, but a devcontainer has neither, and a schedule would push for a checkout that nobody works in. The build costs about 0.8 M tokens and half an agent-day. It deletes no internal code.
