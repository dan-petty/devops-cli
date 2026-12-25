# Design

## Decisions

- **The file is a generated file.** `_sync_mcp_configuration` in `src/devops_cli/commands/devcontainer.py` makes it from `.vscode/mcp.json`, which is tracked and holds `${workspaceFolder}`. So git keeps the source and not the copy.

## Rejected alternatives

- **A tracked file with no absolute path.** It needs the proof that Antigravity starts a server with the project root as its working folder, and that it finds `uv` with no `PATH`. The IDE is not in the image, so no command here can prove that.
