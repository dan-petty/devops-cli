# Proposal: #8323

## Why
`devops openspec archive <change>` currently runs `openspec archive <change> --yes` and then `openspec validate --all --strict` without verifying whether all tasks in `tasks.md` are ticked. Archiving a change that still holds open tasks moves the change folder into `openspec/changes/archive/` and then fails validation, leaving the repository in a half-archived state that fails Static Analysis.

## What Changes
- Run the stock `openspec instructions apply --change <change> --json` command via `OpenSpecTool` in `archive_change` before running `openspec archive <change> --yes`.
- Stop with `ToolExecutionError` before moving any files when `progress.remaining > 0` or any task has `done: false`, naming the `description` of each open task while leaving `tasks.md` unchanged.
- Stop with `ToolExecutionError` before moving any files when `openspec instructions apply` exits non-zero or emits invalid JSON, including its output and exit code.
- Include the instructions command before `archive` in `plan_archive` (shown by `--dry-run`) and update `tests/fixtures/openspec_runs/recorded_runs.json` with the pinned OpenSpec tool's recorded responses.

## Capabilities
- `openspec-archive`: pre-flight task-completion check before archiving a change.

## Impact
- Prevents partially completed OpenSpec changes from being archived into `openspec/changes/archive/`.
- Updates `src/devops_cli/openspec/archive.py`, `src/devops_cli/lang/en/messages.py`, `openspec/specs/openspec-archive/spec.md`, `tests/openspec/test_openspec_archive.py`, `tests/core/test_openspec_command.py`, and `tests/fixtures/openspec_runs/recorded_runs.json`.

## Feasibility
Confirmed against installed `openspec` `2.3.0`: `openspec instructions apply --change <change> --json` returns structured JSON containing `progress.remaining` and `tasks[]` with `done` and `description`. `src/devops_cli/openspec/archive.py` currently starts with `["archive", change, "--yes"]` at line 30.

## Existing Tool Considered
`OpenSpec` (`https://github.com/Fission-AI/OpenSpec`, in-use). Its `instructions apply --change <change> --json` subcommand parses `tasks.md` natively, avoiding any custom Markdown checkbox parser (ADR 0053).
