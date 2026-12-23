# Proposal: #11122

## Why
Each test that uses `chrome_page` starts its own Playwright driver and its own Chrome (#11122). Each browser test of the documentation site also waits 0.5 s for the stop of its file server. The setup of the job compiles all installed packages, and the tests import only a part of them. The layout checks grew to 56 tests, and the job `Browser` now needs most of its limit of 2 minutes. A slow runner takes it above the limit, and GitHub then cancels the job.

## What Changes
- The new session fixture `chrome` of `tests/support/chrome.py` starts Playwright and Chrome one time for each test process.
- `chrome_page` still gives each test a new page of a new context, and closes the context when the test ends.
- The file server of `tests/docs/test_vue_site_layout.py` uses `POLL_INTERVAL_SECONDS` of `tests/support/waits.py`, as the other test servers do.
- The job `Browser` skips the compile step of the setup, as the test shards do.

## Capabilities
None. The same tests run with the same checks.

## Impact
A context has its own cookies, storage and cache, so a test does not see the pages of a different test. A crash of Chrome now fails each test after it, and the job is red in both cases. The change fits one pull request.

## Feasibility
- `pytest_runtest_setup` of `tests/conftest.py` reads the `live` marks of a test before a session fixture starts, so the floor permits the start of Chrome.
- A skip in a session fixture skips each test that uses it, so a host with no Chrome gives the same result as before.
- The synchronous API of Playwright keeps an event loop in the process. The opt-in suite holds no asynchronous test.

## Existing Tool Considered
`pytest-playwright` has the same two scopes for its fixtures. It adds a dependency, and its fixtures do not skip where Chrome is not installed.
