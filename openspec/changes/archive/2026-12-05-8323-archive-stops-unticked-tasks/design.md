# Design

## Decisions
- **Use stock `openspec instructions apply --change <change> --json`**: run through `OpenSpecTool` before `archive_commands` so the pinned OpenSpec CLI (2.3.0) parses `tasks.md` and computes `progress.remaining` and each task's `done` and `description` fields (per ADR 0053).
- **Keep `--yes` on `openspec archive`**: without `--yes`, `openspec archive` prompts interactively on spec updates and hangs in headless runs; keeping `--yes` while guarding open tasks beforehand preserves unattended operation.
- **Propagate failure output and exit code in `ToolExecutionError`**: when `instructions apply` exits non-zero, include both the trimmed output detail and exit code in `ToolExecutionError.message`, and raise before `archive` runs.

## Rejected alternatives
- **Custom regex parser for `tasks.md`**: rejected per ADR 0053 because `openspec instructions apply --json` already exposes canonical task states.
- **Drop `--yes` from `openspec archive`**: rejected because `--yes` is also required to bypass spec-update confirmation prompts.
