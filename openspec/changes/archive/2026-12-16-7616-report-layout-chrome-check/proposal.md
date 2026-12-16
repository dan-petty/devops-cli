# Proposal: Chrome layout check for the report template (#7616)

## Why

The shared report template `src/devops_cli/templates/report.html.j2` has no live browser check (#7616, split from #4754). The review page check of #4720, `tests/roadmap/project_review/test_review_page_browser.py`, opens the other template, `review.html.j2`, with the same stylesheet. So no test opens the margin notes, the chart scroll boxes and the console of the report template in a real browser.

## What Changes

- Add `tests/support/chrome.py`: `launch_chrome` starts Google Chrome with the Playwright channel `chrome`, and the fixture `chrome_page` gives a page of it. `launch_chrome` skips the test only when Playwright reports that Chrome is not found. It installs no browser. `test_review_page_browser.py` and `test_hosted.py` use `chrome_page` in place of their own `sync_playwright` launch.
- Move `_sample_context` of `tests/design/test_report_template.py` to `tests/design/sample_report.py` as `sample_context`, and add `chart_svg`, which gives the SVG chart of `render_svg_pair` with `<text>` elements.
- Add `tests/design/test_report_layout.py`. It renders the sample report with `render_report` in the themes `light` and `dark`, and opens each file in Chrome at 400 px and 1280 px. It checks the sideways scroll, the chart text size, the margin note place, the console errors and the body background.
- Add the new test file to `make test-browser`, so the job `Browser` of `ci.yml` runs it. No workflow file changes.
- Name each test module that marks `google-chrome` live in the reason of `google-chrome` in `NOT_IN_RUNNER` (`src/devops_cli/roadmap/runner_tools.py`), and add a test that fails when a module is not named.
- Add the browser suite item to `docs/TESTING.md`, because the skip of `launch_chrome` is a second capability skip next to the one of the `bwrap` suite.
- The change alters no behavior that a consumer observes. It adds tests, a test helper, a make target argument and the reason text of an internal registry. It has no spec delta and sets `skip_specs: true`.

## Capabilities

- No capability requirements added or modified (`skip_specs: true`).

## Impact

- `tests/support/chrome.py`, `tests/design/sample_report.py`, `tests/design/test_report_layout.py`, `tests/design/test_chrome_fixture.py`
- `tests/design/test_report_template.py`, `tests/design/test_hosted.py`, `tests/roadmap/project_review/test_review_page_browser.py`, `tests/roadmap/test_roadmap_runner_tools.py`
- `src/devops_cli/roadmap/runner_tools.py` (a reason text), `Makefile`, `docs/TESTING.md`
- The job `Browser` of `ci.yml` runs seven more tests, and five of them start Chrome. The job took 61 s, with a limit of 2 minutes.

This change fits in one pull request.

## Feasibility

- Chrome on a host: `uv run python` with `playwright.chromium.launch(channel="chrome")` on the devcontainer (Playwright 1.66.0, `pyproject.toml:79`) raises `BrowserType.launch: Chromium distribution 'chrome' is not found at /opt/google/chrome/chrome`. So a host with no Chrome needs the skip, and `launch_chrome` matches that text.
- Chrome in CI: run 49702383198 of `ci.yml` on `main` ran the job `Browser` on the image `ubuntu-26.04` and logged `11 passed, 2 deselected in 19.02s` for `make test-browser`. Collection started 37 s after the job start, so five more Chrome launches of about 2 s each stay inside the limit of 2 minutes.
- Layout: the devcontainer has no Chrome, so the checks ran in Chromium 160.0.8195.19 through the Playwright browser relay of the project (`playwright.chromium.connect` with `expose_network` for the loopback port 8821). The five tests of the new module that need a browser passed, with the two tests that need none: `7 passed in 10.28s`. The ten review page tests and the Gitea test passed through the new fixture: `11 passed in 23.76s`.
- Boxes of the sample report in pixels: at 1280 px the margin note spans 768 to 1008 and the first paragraph ends at 720. At 400 px the note spans 16 to 384 and ends at 900, and the first paragraph starts at 916. The chart scroll box spans 80 to 720 at 1280 px, so it does not meet the note. The body background is `rgb(255, 255, 255)` in `light` and `rgb(21, 21, 20)` in `dark`.
- The checks can fail: in the same browser, a note with no float at 1280 px, chart text of 10 px, a body of 900 px at 400 px, a note over the chart, a note under the paragraph at 400 px, no note, no chart text, and a console error each made the check of that rule report a problem.
- `render_svg_pair` gives 20 `<text>` elements for the sample chart, with `font-size` of 12px, 14px and 16px.

## Existing Tool Considered

Playwright 1.66.0 is an open, maintained library and a runtime dependency already (`pyproject.toml:79`). It drives the browser. The Google Chrome of the runner image `ubuntu-26.04` is the browser, so no install runs, as the owner decision of 2026-12-02 requires. `pytest-playwright` would add a dependency and a plugin to every test run for a fixture of 15 lines, and it would not remove the check for a missing Chrome, so the change does not use it. The change builds no new tool: it writes about 200 lines of test code. It deletes the two `sync_playwright` launch blocks of `test_review_page_browser.py` and `test_hosted.py`, and the `_sample_context` of `test_report_template.py`, which move to the new helpers.
