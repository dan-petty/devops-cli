# Tasks

## 1. Standard streams and workspace files

Kind: behavior.

- [x] 1.1 Add failing tests in `tests/commands/test_devcontainer_state_workspace.py` for the pipe, the files of a workspace folder, a git repository, a possible secret, a missing folder, an existing `config.yaml` and a link.
  Verification: `$ uv run pytest -n 4 tests/commands/test_devcontainer_state_workspace.py`
- [x] 1.2 Add `WORKSPACE_ROWS`, the status `kept` and the pack and read of a stream to `src/devops_cli/devcontainer/agent_state.py`, and the `-` archive and `--workspace` to the two commands.
  Verification: `$ uv run pytest -n 4 tests/commands/test_devcontainer_state_workspace.py tests/commands/test_devcontainer_export_state.py tests/commands/test_devcontainer_import_state.py`

## 2. Backup, restore and the daily backup

Kind: behavior.

- [x] 2.1 Add `ResticFake` with a record of restic 0.20.0, and failing tests in `tests/commands/test_devcontainer_backup_state.py`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_devcontainer_backup_state.py`
- [x] 2.2 Add the setting, the three credentials, `src/devops_cli/devcontainer/agent_state_backup.py`, the commands `backup-state` and `restore-state`, their plans, and the start from `post-start` and `unlock-keyring`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_devcontainer_backup_state.py tests/commands/test_devcontainer.py tests/security/test_config_declarations.py tests/commands/test_config_audit_keys.py`

## 3. Documents

Kind: other.

- [x] 3.1 Describe the backup, the restore on a new workstation and the offline copy of the password in `docs/DEVCONTAINER_USAGE.md`, and generate the references with `devops docs generate`.
  Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: keep the password of the restic repository, the S3 key and the address of the repository offline before the first backup.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
- A bucket with its key and prune job in dan-petty/homelab, and restic in the devtools image, are changes of those repositories.
