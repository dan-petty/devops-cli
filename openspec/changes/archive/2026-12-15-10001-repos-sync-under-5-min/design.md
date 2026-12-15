# Design

## Decisions

- **Verbose-only timing**: Print per-clone and per-step (`fetch`, `pull`, `push`) times and the `Total:` line only with `--verbose`. Do not add a `-v` alias because `-v` is the global `--version` option.
- **Bounded pool of four**: Run clones in `ContextPropagatingThreadPoolExecutor(max_workers=min(4, len(repos_list)))`. Keep each clone's steps sequential because pull and push depend on fetch.
- **Input-order buffered output**: Return a `_RepoSyncResult` dataclass from each worker containing buffered messages (including optional buffered messages from `sync_repo_to_gitea`) and step durations. Print all results on the main thread in input order after workers complete.
- **Project clock and formatter seams**: Measure elapsed seconds with `devops_cli.core.clock.monotonic` and format with `devops_cli.output.format_duration` so tests can patch the clock seam cleanly.
- **Failure isolation**: Record fetch, pull, and push errors per clone, continue all remaining clones, print the failed clone in its input-order slot, and exit 1 after the summary.

## Rejected alternatives

- **Always print step times**: Adds noise to routine sync output and breaks the compact one-line-per-clone default summary.
- **Replace sync with `gita`**: Loses per-remote error reporting, Gitea sync, dry-run planning, workspace reload, and ordered per-step timing, while introducing a second repository registry.
- **`git fetch --all --jobs=4` per clone**: Loses per-remote failure attribution needed to decide whether `origin` failed before Gitea pushes.
- **Unbounded thread pool**: Starts all 13 fetches concurrently and can overload local I/O and remote servers.
- **Live printing from workers under a lock**: Outputs clones in non-deterministic completion order instead of input order.
