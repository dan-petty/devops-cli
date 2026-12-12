# Tasks: #8889

## 1. Behavior

- [x] 1.1 Add the tests of the lychee scope, the limits, the 0.24 report form and the timeout error to `tests/roadmap/steps/test_roadmap_step_pages_health.py`. Add the test of the exit code, the error line and `result=failed` to `tests/commands/test_roadmap_step_pages_health.py`. The tests fail on `origin/main`.
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_pages_health.py tests/commands/test_roadmap_step_pages_health.py -k lychee`
- [x] 1.2 Add `--include`, `--exclude`, `--timeout` and `--max-retries` to the lychee argv of `_check_404_pages`. Pass the run limit to `run_subprocess`, and raise `ToolExecutionError` for `subprocess.TimeoutExpired`. Add the three constants and their classes.
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_pages_health.py tests/commands/test_roadmap_step_pages_health.py tests/roadmap/test_roadmap_limit_classes.py`
- [x] 1.3 Run the new argv of lychee 0.24.2 against the 165 sitemap pages of the live site. Run the old argv for at most 300 s.
  - Verification: `$ lychee --format json --no-progress --include '<pattern>' --exclude '.*' --timeout 20 --max-retries 2 <sitemap URLs>` ends in less than 60 s.

- [x] 1.4 Accept only the lychee exit codes 0 and 2 with a JSON object on stdout, and raise `ToolExecutionError` for another result. Add the tests of exit codes 1 and 3, of output that is not a JSON object, and of the CLI exit code and `result=failed`.
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_pages_health.py tests/commands/test_roadmap_step_pages_health.py -k lychee`

- [x] 1.5 In the home-page fallback, give lychee the home page as its one input, not the internal links of the home page. Test the three fallback cases with the report form of lychee 0.24.
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_pages_health.py -k home_page`

## 2. Documents

- [x] 2.1 Give the scope, the limits, the timeout error and the exit code error in the module text of `pages_health.py` and in three new requirements of the `github-pages` spec. Give the input pages of the fallback in the requirement "Internal 404 check with lychee".
  - Verification: `$ uv run devops docs check`
