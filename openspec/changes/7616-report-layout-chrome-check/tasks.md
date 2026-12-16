# Tasks

## 1. Behavior: shared Chrome fixture

- [x] 1.1 Add `tests/design/test_chrome_fixture.py` with three tests of `launch_chrome`: it starts the channel `chrome`, it skips where Playwright finds no Chrome, and it does not skip for another launch error. The tests fail first, because `tests/support/chrome.py` does not exist.
  - Verification: `$ uv run pytest -n 0 -q tests/design/test_chrome_fixture.py`
- [x] 1.2 Add `tests/support/chrome.py` (`launch_chrome` and the fixture `chrome_page`). Use `chrome_page` in `test_review_page_browser.py` and `test_hosted.py` in place of their own `sync_playwright` launch.
  - Verification: `$ uv run pytest -n 0 -q -m browser -rs tests/design/test_hosted.py tests/roadmap/project_review/test_review_page_browser.py`
- [x] 1.3 Check that no browser test module starts Playwright itself.
  - Verification: `$ ! git grep -n sync_playwright -- tests/design/test_hosted.py tests/design/test_report_layout.py tests/roadmap/project_review/test_review_page_browser.py`

## 2. Behavior: shared sample report

- [x] 2.1 Add `test_sample_report_holds_a_margin_note_before_its_paragraph_and_chart_text` to `tests/design/test_report_template.py`. It imports `chart_svg` and `sample_context` from `tests/design/sample_report.py`, so it fails first.
  - Verification: `$ uv run pytest -n 0 -q tests/design/test_report_template.py`
- [x] 2.2 Add `tests/design/sample_report.py` with `sample_context`, moved from `test_report_template.py`, and `chart_svg`.
  - Verification: `$ uv run pytest -n 0 -q tests/design/test_report_template.py`

## 3. Browser test of the report layout

- [ ] 3.1 Add `tests/design/test_report_layout.py` with the marks `browser` and `live("google-chrome", "node")`. It checks the six rules of the issue in four views, and the body background in two themes. This group has no failing first test: no host here has Chrome, so the job `Browser` of CI is the proof.
  - Verification: `$ uv run pytest -n 0 -q -m browser -rs tests/design/test_report_layout.py`
- [ ] 3.2 Add `tests/design/test_report_layout.py` to the target `test-browser` of the `Makefile`.
  - Verification: `$ make -n test-browser | grep -F tests/design/test_report_layout.py`

## 4. Behavior: runner tool registry

- [ ] 4.1 Add `test_the_google_chrome_reason_names_each_test_module_that_marks_it_live` to `tests/roadmap/test_roadmap_runner_tools.py`. It fails first, because the reason names no module.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_roadmap_runner_tools.py`
- [ ] 4.2 Name the three modules in the reason of `google-chrome` in `NOT_IN_RUNNER` (`src/devops_cli/roadmap/runner_tools.py`).
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_roadmap_runner_tools.py`

## 5. No browser install, no workflow change

- [ ] 5.1 Check that no workflow step and no make target installs a browser.
  - Verification: `$ ! git grep -n -E 'playwright[[:space:]]+install|apt-get[[:space:]]+install' -- .github/workflows Makefile`
- [ ] 5.2 Check that the pull request changes no workflow file.
  - Verification: `$ test -z "$(git diff --name-only origin/main...HEAD -- .github/workflows)"`

## 6. Documents

- [ ] 6.1 Add the browser suite item to `docs/TESTING.md`, and name it in the sentence about the `bwrap` suite.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: run `uv run devops gh run view <run_id> --log` for the CI run of the pull request, and post one comment that says whether the log of the job `Browser` shows the tests of `tests/design/test_report_layout.py` as passed and not skipped.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
