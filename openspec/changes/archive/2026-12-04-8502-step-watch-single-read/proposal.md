# Proposal: #8502

## Why

`watch` in `src/devops_cli/roadmap/steps/watch.py` holds a second loop that polls a pull request (#8502). In block mode, the default of `devops roadmap step watch`, the loop reads the pull request every `--interval` seconds (default 60) until `--timeout` (default 3600) passes. It counts failed reads against its own limit, `_MAX_CONSECUTIVE_READ_FAILURES`. No code, manifest, workflow or skill runs the command. The watch row of the Service reads the open pull requests every 3 minutes and uses only the pure functions of the module. A person or a job that must wait for the checks of a pull request has `devops pr monitor`. Thus nothing uses the loop.

## What Changes

- `watch(repo, pull, expected_head=None)` reads the pull request and its check runs one time and returns one verdict. It takes no `timeout`, `interval`, `block` or `status_callback` argument, and it calls neither `clock.sleep` nor `clock.monotonic`.
- A head whose commit message holds `[skip ci]` gets the verdict PENDING, as before: `verdict` gives no verdict for it, and `watch` gives PENDING in its place.
- A failed read raises its error at once. The command prints "Could not watch PR #<n>" and exits with code 1. Before, block mode read again until 3 reads in a row failed.
- `devops roadmap step watch` loses `--block/--no-block`, `--timeout` and `--interval`, and their help fields go. A call with one of these options stops with a usage error (exit code 2).
- The options of a command are observable, so the change has a spec delta in `pr-monitor`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `pr-monitor`: the roadmap step `watch` reads a pull request one time and prints one verdict.

## Impact

- `src/devops_cli/roadmap/steps/watch.py`, `src/devops_cli/commands/roadmap_step_watch.py` and `src/devops_cli/lang/en/help.py`.
- `docs/commands/roadmap.md`, which `devops docs generate` writes.
- The tests of the step and of the command use the `clock` fixture and the `github_api_and_gh` fake. They patch no devops-cli name.
- The watch row of the Service and `devops pr monitor` do not change.

## Feasibility

- `git grep -n "step watch"` on `origin/main` (release 0.285.5) finds the command only in its own module, its command tests, its generated reference `docs/commands/roadmap.md` and the archived change of #5021. `git grep -n 'command("watch"'` finds its registration at `src/devops_cli/commands/roadmap_step.py:35`. No manifest, workflow or skill calls it.
- `src/devops_cli/roadmap/watch_row.py:113-123` imports `verdict`, `due_steps` and the other pure functions of the module, and not `watch`. The row runs every `DEFAULT_ROADMAP_WATCH_INTERVAL_MINUTES` (3) minutes.
- `devops pr monitor`, also registered as `devops pr wait` (`src/devops_cli/commands/pr.py:863-864`), waits for the checks of a pull request.
- The new tests fail on the base. `test_watch_reads_once_and_returns_pending` fails because the loop waits and reads the pull request again until the quota of the rate limiter is out of date. `test_watch_cmd_refuses_poll_options` fails because the command takes `--interval 5` and exits 1, not 2.

## Existing Tool Considered

`devops pr monitor` is the tool that waits for a pull request, and the watch row of the Service reads the open pull requests at its own interval. The change builds nothing. It deletes the block loop of `watch`, the constant `_MAX_CONSECUTIVE_READ_FAILURES`, the options `--block/--no-block`, `--timeout` and `--interval`, their help fields `step_watch_block`, `step_watch_timeout` and `step_watch_interval`, and the three step tests that patched `_read_watch_state` and the clock.
