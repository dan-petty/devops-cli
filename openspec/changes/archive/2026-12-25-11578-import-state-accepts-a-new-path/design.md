# Design

## Context

See `proposal.md` for the motivation. `CheckoutMove.parse` (`src/devops_cli/devcontainer/agent_state.py:169-178`) checks map syntax only. `plan_import` (`src/devops_cli/devcontainer/agent_state.py:338-354`) calls `_move`, which refuses an old path that has no folder in the archive (`src/devops_cli/devcontainer/agent_state.py:308-325`), then builds one `ImportStep` for each file with its target path. `import_state` calls `plan_import` for both a dry run and a real run, and calls `apply_import` only when the run is not a dry run (`src/devops_cli/commands/devcontainer.py:1671-1672`). The non-JSON output prints kept-newer warnings, the backup path and counts only (`src/devops_cli/commands/devcontainer.py:1689-1702`).

## Goals / Non-Goals

**Goals:**

- Refuse a mapped new path that is not an existing directory before any step is built, in a real import and in a dry run.
- Name each target Claude Code and Kilo memory folder in the non-JSON output of an import and a dry run.
- Keep the `--json` payload and the existing old-path, collision and path-length refusals.

**Non-Goals:**

- Check that the new path is a Git checkout or the root of a repository. The issue asks for a folder that exists on the workstation.
- Check the old path on the workstation. The archive must hold its memory folder, as it does today.
- Add memory folder names to the JSON output.

## Decisions

- Validate every `move.new` with `Path(move.new).is_dir()` at the start of `plan_import`, before `_move` builds renamed files. `plan_import` is the shared path of both modes, and the check runs before any write. Add a message template such as `state_map_missing_new` to `src/devops_cli/lang/en/errors.py` that names the path and says that no file changed. Validation runs before the old-path check, so a missing new path is reported first.
- Derive the target memory folders from the planned `ImportStep` values, not from the archive names. Add a pure helper in `agent_state.py` that maps each step to its memory folder with the two memory rows of `STATE_ROWS`: `<claude-root>/projects/<project>/memory` for Claude Code and `<data-root>/kilo/memory/<project>` for Kilo. The step for `settings.json` adds no folder. Return each unique folder once, sorted by path. Both of the 2 entries of `_PROJECT_FOLDERS` (`src/devops_cli/devcontainer/agent_state.py:263-267`) are covered.
- Include a folder for every planned step, whatever its status (`added`, `replaced`, `unchanged` or `kept-newer`). A dry run has the same plan as a real run, and a run that keeps a newer note still shows the folder that the note belongs to. Print one line for each folder before the summary in the non-JSON branch of `import_state`, with a message such as `import_state_memory_folder` in `src/devops_cli/lang/en/messages.py`.
- Tests must create each mapped new path as a real directory. The existing tests use fixed paths such as `/workspaces/dev/repos/my_app.v2`, which do not exist on the test host (`tests/commands/test_devcontainer_import_state.py:15-23`). Move valid mapped paths under `tmp_path` and derive the expected Claude Code and Kilo folder names from the actual directory paths. Keep the error cases with temporary paths.

## Rejected alternatives

- Validate in `CheckoutMove.parse`. `parse` owns the `OLD=NEW` syntax and checks only that both paths start with `/` (`src/devops_cli/devcontainer/agent_state.py:169-178`). A filesystem check there would make map parsing depend on the workstation and would fail before the archive is read.
- Validate in `apply_import`. A dry run calls `plan_import` and not `apply_import` (`src/devops_cli/commands/devcontainer.py:1672`), so a dry run would still accept a missing new path and exit 0.
- Print the archive source folder names. `_move` (`src/devops_cli/devcontainer/agent_state.py:320-324`) keeps or renames archive names, and `plan_import` maps them to targets at `src/devops_cli/devcontainer/agent_state.py:351`. Source names show the old path and do not name the folder that sessions read after the import.

## Risks / Trade-offs

- The check reads the directory state at `plan_import` and does not lock the path. A directory removed during the same command run is not checked again; the import is one local process and makes no retry.
- A run with only unchanged or kept-newer notes still prints their memory folders. This matches the planned steps and the dry-run output, and tells the operator where the notes belong.

## Open Questions

None.
