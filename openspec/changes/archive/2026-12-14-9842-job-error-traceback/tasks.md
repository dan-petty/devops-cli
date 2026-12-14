## 1. Implementation
- [x] Add `_print_unexpected_traceback` in `src/devops_cli/main.py` gated on `runs_in_cluster()`
- [x] Call `_print_unexpected_traceback(failure.unhandled)` in `_delegate` after `print_error`

## 2. Tests and Verification
- [x] Add tests for cluster pod, workstation, `DevOpsCLIError`, declined prompt (`None`), and CLI entry point in `tests/commands/test_command_error_exit.py`
- [x] Archive OpenSpec change and run quality checks
