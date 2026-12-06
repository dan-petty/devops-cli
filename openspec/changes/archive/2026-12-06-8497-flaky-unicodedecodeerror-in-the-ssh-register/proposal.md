# Proposal

## Why

Issue #8497 reports that `tests/crypto/test_ssh.py::test_register_titles_a_key_with_its_own_prefix_or_with_the_prefix_of_the_project` fails now and then in CI with `UnicodeDecodeError: 'utf-8' codec can't decode byte 0x8f in position 1: invalid start byte` at `tests/crypto/test_ssh.py:918`, and passes when the same test runs again. The test decodes every body in the fake's record of requests, and that record holds every request the HTTP entry point sends while the fake's transport is installed, a request of another test's thread in the same xdist worker among them, so one body that is not UTF-8 stops the test. A check that fails at random hides a real failure and costs a full CI rerun.

## What Changes

- The tests of the file read the requests of the two endpoints that hold a key, and no other request of the record. `tests/crypto/test_ssh.py` gets one module-level tuple of the endpoints beside `_accept_keys`, and one helper that returns the recorded requests for them. The five readings of `github_api.sent` in that file (lines 533, 887, 918, 1022 and 1300) read through them.
- A regression test sends a protobuf body through the HTTP entry point before it runs `ssh register`, as the record takes a request of another test's thread, and asserts the two titles. It fails on the current tree with the message of the issue and passes with the helper.
- The change fits one pull request.
- The change adds the capability `test-double-records`: a test reads the requests of the endpoints that it routes from the record of a fake, and the five readings of `tests/crypto/test_ssh.py` read only their key requests. It changes no `devops` command, option or message, no manifest and no service behavior, so no existing capability changes.

## Capabilities

### New Capabilities

- `test-double-records`: the record that a fake keeps of the requests it answers, and what a test may read from it. A test reads the requests of the endpoints that it routes, so a request that another test's thread sends on the same xdist worker cannot reach its assertion, and the register tests of `tests/crypto/test_ssh.py` read only their key requests.

### Modified Capabilities

None.

## Impact

- Tests: `tests/crypto/test_ssh.py` (the endpoint tuple, the helper, five readings and one new test).
- Specs: `openspec/changes/8497-flaky-unicodedecodeerror-in-the-ssh-register/specs/test-double-records/spec.md` (new).
- No path under `src/`, no dependency, no manifest, no document and no workflow changes.

## Acceptance

- Criterion 1 (the test reads the request body in a way that does not depend on the order or the encoding of other tests): group 1. The helper reads only the requests of the endpoints the test routes, so the order of the record and the encoding of another test's body do not reach the assertion.
- Criterion 2 (the shard that holds the test passes 20 times in a row in CI): pending an agent after the merge, because no local run can show 20 CI runs (the bullet under Workflow follow-up).
- The issue's body also asks whether #8495 is a duplicate. The two items name the same test, the same file and the same line, so the roadmap workflow closes one of them naming the other: the bullet under Workflow follow-up.

## Existing code

- The fake keeps its record as it is. `GitHubApiDouble.__init__` already gives each instance its own `sent` list (`tests/support/fakes/github.py:279`), so the change replaces no class-level default and adds no `dataclasses.field`.
- The transport stays as it is. `tests/support/fakes/github.py:302-304` `_handle` records each request the installed transport receives, and `tests/support/fakes/github.py:491` installs that transport for every client the HTTP entry point builds (`src/devops_cli/http/entry.py:253-267`). The change leaves both: the fake is the seam of the tests that use it, and a test reads its own requests.
- The change deletes the five inline readings of `github_api.sent` that treat the record as the requests of one test (`tests/crypto/test_ssh.py:533`, `:887`, `:918`, `:1022` and `:1300`). It deletes no other code.

## Feasibility

Checked on 2026-12-06 against `origin/main` at `78bb16ddd`.

- The failing reading. `tests/crypto/test_ssh.py:918` is `assert (result.exit_code, [json.loads(sent.content)["title"] for sent in github_api.sent]) == (...)`. Every element of `sent` is decoded, so one body that is not UTF-8 stops the test.
- The message of the CI run. `uv run python -c "import json; json.loads(b'\x0a\x8f\x01')"` raises `UnicodeDecodeError: 'utf-8' codec can't decode byte 0x8f in position 1: invalid start byte` with Python 3.14.10, which is the message of run 47395558257.
- The record is per instance, not class-level. `tests/support/fakes/github.py:279` sets `self.sent: list[httpx2.Request] = []` in `GitHubApiDouble.__init__`, and `git log -S "self.sent: list[httpx2.Request]" -- tests/support/fakes/github.py` prints `954914e24`, so no version of the fake had a class-level list. The refine design in the issue body ("give each `GitHubApiFake` its own `sent` list with `dataclasses.field(default_factory=list)`") has no default to replace.
- The record is process-wide, so it is not the test's own. A probe test that holds the `github_api` fixture, opens `http_client(EgressLevel.PRIVATE)` and posts `b"\x0a\x8f\x01"` to `https://collector.example.com/v1/traces` from a second thread asserts `[(request.url.host, request.content) for request in github_api.sent] == [("collector.example.com", b"\x0a\x8f\x01")]` and passes. The fake records a request that is not GitHub's, from a thread the test did not start through the CLI.
- The fix works and the failure reproduces. A probe copy of the register test, with that post before the `cli` call, raises the message of the CI run with the reading of line 918, and gives `(0, ['devops_cli-id_ed25519-20260831', 'devops_cli-id_ed25519-20260831'])` with the reading filtered to `/user/keys` and `/user/ssh_signing_keys`.
- The test passes alone. `uv run pytest tests/crypto/test_ssh.py -k register_titles_a_key -n0` prints `3 passed, 83 deselected in 0.98s` with pytest 9.2.0, as the issue reports.
- The size of the set. `grep -n "github_api.sent" tests/crypto/test_ssh.py` prints five lines: 533, 887, 918, 1022 and 1300. Each of the five reads the record as the requests of one test, and each reads through the helper after the change. The readings of other files are out of this change: `git grep -l "github_api.sent" -- tests | wc -l` prints 49 files, and the issue names this file.
- Not confirmed: which test of shard 5 leaves the request in flight. The CI log holds no stack of the sending thread, and a local run of `tests/telemetry` and of `tests/roadmap/references` before this file recorded no body that is not UTF-8 (a scratch pytest plugin printed each recorded body that does not decode as UTF-8). The fix does not need the sender: it reads the endpoints the test routes.

## Existing Tool Considered

pytest 9.2.0 (`https://github.com/pytest-dev/pytest`, MIT) is the runner of the repository, and the alternatives block of the issue records the verdict `in-use`. It gives a function-scoped fixture, which the fake already uses, and it has no guard against a test that reads a record of the process: the change adds one helper and one test and no dependency. The change builds no tool, and it deletes the five inline readings of `github_api.sent` in `tests/crypto/test_ssh.py` named under Existing code.
