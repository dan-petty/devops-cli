## Tasks

- [x] 1. Move `implement_pull` imports in `src/devops_cli/commands/pr.py` into `_validate_pr_ready` and `check_readiness` and place `Draft` under `TYPE_CHECKING`.
- [x] 2. Start `start_time` before `import_module` in `src/devops_cli/main.py::_delegate`.
- [x] 3. Add tests in `tests/commands/test_gh_import_and_delegate_duration.py` and verify `tests/commands/test_pr.py` and `devops docs check`.
