# Proposal: #10001

## Why

`devops repos sync` ran clones one after another and printed no per-clone or per-step elapsed time. A full run over 13 clones took 7 min 24 s on 2026-12-14, above the 5 min budget in AGENTS.md rule 5.

## What Changes

- Add a `--verbose` option (no `-v` alias) to `devops repos sync` that prints the total elapsed time and each clone's total, fetch, pull, and push times through `format_duration` using `devops_cli.core.clock.monotonic`.
- Keep the default `devops repos sync` summary compact with one line per clone and no step times.
- Run clones in parallel inside a bounded `ContextPropagatingThreadPoolExecutor` of at most four workers while keeping each clone's steps sequential, buffering messages per clone, and printing results in input order.
- Report failed clones in input order, continue the remaining clones, and exit 1.
- Regenerate `docs/CLI_REFERENCE.md`, `docs/MCP_TOOLS.md`, and `docs/commands/repos.md`.

## Capabilities

- **Modified**: `git-sync` — adds `--verbose` per-clone/per-step timing and bounded parallel clone synchronization with input-order reporting.

## Impact

- Users and agents get faster `devops repos sync` runs within the 5 min budget and can pass `--verbose` to inspect slow clones or steps.
- No new dependencies, no new per-branch git calls, and full backward compatibility for default output and error exit codes.

## Feasibility

Verified against `src/devops_cli/commands/repos.py`, `src/devops_cli/gitea/remotes.py`, and live `time uv run devops repos sync` runs on the 13 workspace clones. `git fetch --prune` runs once per remote and `git for-each-ref` runs once per clone; no per-branch git calls exist.

## Existing Tool Considered

Considered `gita` (https://github.com/nosarthur/gita, fetched 2026-12-15), an open tool for parallel git commands across clones. `gita` lacks per-clone step timing, Gitea default-branch pushes, workspace reload, dry-run planning, and ordered summaries, and keeps its own repository registry. Building the bounded pool and timing breakdown on top of `git` CLI and `devops_cli.telemetry.ContextPropagatingThreadPoolExecutor` costs about 4,000 tokens to write, 500 tokens per month to maintain, and under one day to implement and verify.
