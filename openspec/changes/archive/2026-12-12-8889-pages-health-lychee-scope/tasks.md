# Tasks: #8889

## 1. Behavior

- [x] 1.1 Add the tests of the lychee scope, the limits, the 0.24 report form and the timeout error to `tests/roadmap/steps/test_roadmap_step_pages_health.py`. Add the test of the exit code, the error line and `result=failed` to `tests/commands/test_roadmap_step_pages_health.py`. The tests fail on `origin/main`.
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_pages_health.py tests/commands/test_roadmap_step_pages_health.py -k lychee`
- [x] 1.2 Add `--include`, `--exclude`, `--timeout` and `--max-retries` to the lychee argv of `_check_404_pages`. Pass the run limit to `run_subprocess`, and raise `ToolExecutionError` for `subprocess.TimeoutExpired`. Add the three constants and their classes.
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_pages_health.py tests/commands/test_roadmap_step_pages_health.py tests/roadmap/test_roadmap_limit_classes.py`
- [x] 1.3 Run the new argv of lychee 0.24.2 against the 165 sitemap pages of the live site. Run the old argv for at most 300 s.
  - Verification: `$ lychee --format json --no-progress --include '<pattern>' --exclude '.*' --timeout 20 --max-retries 2 <sitemap URLs>` ends in less than 60 s.

## 2. Documents

- [x] 2.1 Give the scope, the limits and the timeout error in the module text of `pages_health.py` and in two new requirements of the `github-pages` spec.
  - Verification: `$ uv run devops docs check`
