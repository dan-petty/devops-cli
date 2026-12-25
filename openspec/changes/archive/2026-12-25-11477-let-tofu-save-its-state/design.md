# Design

## Decisions

1. **One option of the seam, and no second way to stop a child.** `run_subprocess(interrupt_grace=<seconds>)` puts one step before the stop that exists: SIGINT, and that time to end. SIGTERM, 3 s and SIGKILL follow only when the child still runs. A caller that does not set the option gets the same calls as before.
2. **SIGINT, not SIGTERM.** OpenTofu takes both as the order to stop. Its provider plugins ignore SIGINT and end at SIGTERM. A resource whose plugin has ended is lost, so no process of the tree gets SIGTERM while `tofu` works.
3. **A captured child gets a session of its own.** In the group of the caller it gets the SIGINT of the terminal, and `devops` cannot know this: a SIGINT can also come from another process. In a session of its own, `devops` sends each signal, so `tofu` gets one. A child whose output is not captured can need the terminal, so it stays, and `devops` holds SIGINT while it runs (#11486).
4. **A second Ctrl+C ends the wait.** The child then gets SIGTERM, which `tofu` takes as its second signal, and SIGKILL 3 s later. Two presses in the 0.25 s that `subprocess` waits after a Ctrl+C count as one.
5. **The limit is not the end.** An unattended run keeps the limit of 1800 s, gets one interrupt there and ends after 600 s more at the latest. OpenTofu waits for the resource in flight, and a cloud resource can take minutes. A provider that supports the stop of a resource ends sooner.
6. **SIGTERM to `devops` uses the same step.** `stop_children` sends the one SIGINT to such a child in place of SIGTERM, sends nothing to its descendants, and waits for the same time. Each other child gets SIGTERM and 6 s as before. A record of the interrupted children keeps a SIGTERM in the grace from sending a second SIGINT.
7. **A captured child writes to two files with no name, and not to pipes.** A pipe needs a process that reads it. The SIGTERM handler interrupts the thread that reads, so a `tofu` that writes more than 64 KB in the grace blocked until SIGKILL. When `devops` itself is gone, SIGPIPE ends `tofu` at its next line. With a file, `tofu` saves its state in both cases. The files have no name and mode 0600, and the system removes them after their last process.
8. **The seam says what happens.** The output of the child is captured, so a person sees nothing for minutes and presses Ctrl+C again. One line on standard error names the program, the time and the effect of a second Ctrl+C.
9. **One function knows the commands.** `tf_interrupt_grace` reads the verb: `apply`, `destroy`, `import`, and `state` with any subcommand but `list`, `show` and `pull`. An unknown subcommand counts as a write.
10. **The MCP call waits longer than the command in it.** The server interrupts the nested `devops`, and that interrupts `tofu`. With the same time on both levels, the outer SIGKILL could come first.

## Rejected alternatives

- **No limit for an unattended run.** A `tofu` that hangs would hold the lock and its job for ever.
- **A longer grace for each child.** A stop of `git` or `kubectl` would then take minutes too.
- **Pipes that the SIGTERM handler reads.** The handler would read at the same time as the call that it interrupts or as a worker thread, and a `tofu` whose `devops` is gone would still end at its next line.
- **A background process group in the session of the caller.** The child keeps `/dev/tty`, but a read from the terminal stops the child, and the run hangs.
- **`stop_children` with no SIGKILL for `tofu`.** The process of a pod must end by itself.

## Risks

- Kubernetes sends SIGKILL to a pod 30 s after SIGTERM by default. A pod that runs one of these commands needs a longer `terminationGracePeriodSeconds`. None exists today.
- After a SIGTERM, `devops` ends without the output of `tofu`: nobody sees which resources are done. The state has them.
- `devops` can wait for 600 s after a SIGTERM. A second SIGTERM does nothing. SIGKILL ends `devops` at once and leaves `tofu`, which got its interrupt, saves its state and frees the lock.
- A person who presses Ctrl+C in a run that asked for an approval, and then sends SIGTERM to `devops`, gives `tofu` two signals. The terminal sent the first one, so `devops` does not know it.
- When the terminal closes, SIGHUP ends `devops`. A captured `tofu` gets no signal, holds the lock, goes on to the end of its work and saves the state. A SIGKILL of `devops` before any other stop does the same. No limit ends such a `tofu`, and its output is lost.
- A program between the person and `devops` can end `devops` sooner. `subprocess.run` of Python sends SIGKILL 0.25 s after a Ctrl+C. `make` and `uv run` wait.
- `devops uv run devops tf apply`, a `devops` in a `devops`, is stopped as any other child: the outer one signals each descendant.
- Ctrl+Z stops `devops` and not a captured `tofu`.
- A cancelled or timed-out `tf_apply` call keeps its slot of the MCP server until `tofu` has ended, for up to 630 s.
