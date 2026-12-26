# Proposal

## Why

A lost disk loses each memory note since the last `devops devcontainer export-state`, because the state moves only when a person runs the command and copies the archive (#11581). A workspace folder that holds the clones is no git repository, so its `config.yaml` and its agent files have no copy at all.

## What Changes

- `export-state -` writes the archive to stdout and `import-state -` reads it from stdin. The messages go to stderr.
- `export-state --workspace <folder>` adds the files of `WORKSPACE_ROWS` for a folder in no git repository. `import-state --workspace <folder>` restores them. An import keeps an existing `config.yaml`.
- `devops devcontainer backup-state` makes a restic snapshot of that archive in the repository of `devcontainer.backup_repository`. `devops devcontainer restore-state` imports the newest snapshot.
- `devops devcontainer post-start` starts a detached backup when the last one is older than one day, and warns one time about a failed one.
- The commands, options, a setting and messages are new, so the change carries two spec deltas.

The change fits one pull request.

## Capabilities

### New Capabilities

- `devcontainer-agent-state-backup`: the restic snapshots of the agent state, the restore and the daily backup.

### Modified Capabilities

- `devcontainer-agent-state`: add the standard streams and the workspace files.

## Impact

- Source: `src/devops_cli/devcontainer/agent_state.py`, `agent_state_backup.py` and `devcontainer_plans.py`, `src/devops_cli/commands/devcontainer.py`, `src/devops_cli/config/`, `src/devops_cli/lang/en/`.
- Tests: `tests/commands/test_devcontainer_backup_state.py`, `tests/commands/test_devcontainer_state_workspace.py`, `tests/support/fakes/restic.py`.
- Documentation: `docs/DEVCONTAINER_USAGE.md` and the generated references.

## Feasibility

**Premise verdict:** holds

- `STATE_ROWS` in `src/devops_cli/devcontainer/agent_state.py` had 3 `keep` rows, and none names a file of a workspace folder.
- restic 0.20.0 with a local repository: `restic backup --stdin-from-command -- <program>` makes a snapshot of the output of the program. When the program exits 1, restic exits 1 and makes no snapshot. `restic dump latest /<file>` writes the file to stdout.
- The exit codes of restic 0.20.0: 10 when the repository does not exist, 12 for a wrong password.
- The devtools image 1.18.1 has no restic (`git grep -il restic` in dan-petty/devtools finds no file). So the commands stop with an install hint until an image has it.

## Existing Tool Considered

[restic](https://github.com/restic/restic) (BSD-2-Clause) makes the snapshots, the encryption and the transfer to S3. The homelab uses it through K8up. The change builds only the call of restic and the record of the last run. `devops store` has no encryption on the client and no snapshots, and rclone has no snapshots. The change deletes no internal code.
