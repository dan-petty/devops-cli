# Tasks

## 1. Behavior

- [x] 1.1 Implement `purge_entry` and `restore_entries` in `src/devops_cli/roadmap/brain_purge.py`
  - Verification: `$ uv run pytest tests/roadmap/test_brain_purge.py tests/roadmap/test_brain_restore_entries.py -q`
- [x] 1.2 Add CLI subcommands `purge` and `restore-entries` and WorkflowTemplate template `brain-purge`
  - Verification: `$ uv run pytest tests/roadmap/test_brain_purge.py -q`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md`, `SECURITY.md`, and generated command docs
  - Verification: `$ uv run devops docs check`
