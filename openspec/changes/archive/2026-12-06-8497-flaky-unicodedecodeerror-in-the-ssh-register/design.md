# Design

## Context

See `proposal.md` — Why. What shapes the fix:

- The reading. `tests/crypto/test_ssh.py:918` decodes every element of `github_api.sent`, and `:533`, `:887`, `:1022` and `:1300` read the same list the same way: five readings, and each treats the list as the requests of one test.
- The record. `GitHubApiDouble._handle` (`tests/support/fakes/github.py:302-304`) appends each request the installed transport receives to `sent` and to `timeouts`. `GitHubApiDouble.__init__` gives each instance its own list (`tests/support/fakes/github.py:279`).
- The transport. The `github_api` fixture (`tests/support/fakes/github.py:505`) calls `serve_github_api` (`:461`), which calls `install_transport(api.transport)` (`:491`). `install_transport` (`src/devops_cli/http/entry.py:253-267`) sets one hook for every client the entry point builds, and `tests/support/fakes/github.py:6` states it: the hook "gives every client the HTTP entry point builds".
- The constraint. `addopts` (`pyproject.toml:419`) sets `-n logical --dist worksteal`, so tests of different files share a worker in an order that changes between runs, and a request of one test can be in flight while another test runs. The reading must not depend on that.

## Goals / Non-Goals

**Goals:**

- Each of the five readings reads only the requests of the endpoints that its test routes.
- The rule of the reading stands in the living spec, as the new capability `test-double-records`.
- One test reproduces the failure of the issue without CI, and fails on the current tree with the message of the CI run.

**Non-Goals:**

- No change to the fake's record, to `_handle`, to the transport hook or to the `sent`/`timeouts` pair. The fake stays the seam of the tests that use it.
- No change to a test of another file. The issue names this file, and 49 test files read the record (`git grep -l "github_api.sent" -- tests | wc -l`).
- No change to `src/`, to the requests that `ssh register` sends, or to the messages it prints.

## Decisions

- **Read the record by endpoint.** `tests/crypto/test_ssh.py` gets `_KEY_ENDPOINTS = ("/user/keys", "/user/ssh_signing_keys")` at module level beside `_accept_keys` (`:867-870`, which already writes the two paths as a literal), and a helper:
  `def _key_requests(github_api: GitHubApiFake) -> list[httpx2.Request]` returning `[sent for sent in github_api.sent if sent.url.path in _KEY_ENDPOINTS]`.
  The five readings use it: `:533` takes the last key request, `:887`, `:918` and `:1022` decode the bodies of the key requests, and `:1300` compares their method and path. A request to another path, with any body, cannot reach an assertion.
- **Filter on the path, not on a position or a count.** A request of another thread can arrive before the first key POST, between the two, or after the second. A slice of the last two, or a start index at the first key request, takes a foreign body in the middle case and drops a key body in the last, so the filter is on the path of each request.
- **One owner for the two paths.** `_accept_keys` and the helper read `_KEY_ENDPOINTS`, so a route and a reading cannot drift apart. The tuple stays in the test module: it is the set of endpoints the test routes, and `src/devops_cli/config/constants.py:1057` `CONST_GITHUB_SSH_KEY_ENDPOINT_SCOPES` already owns the production set that `src/devops_cli/github/ssh.py:55` sends.
- **Reproduce the mechanism in the regression test, not the record.** The new test `test_register_reads_no_body_of_a_request_to_another_endpoint` posts `b"\x0a\x8f\x01"` with `Content-Type: application/x-protobuf` to `https://collector.example.com/v1/traces` through `http_client(EgressLevel.PRIVATE)` before it runs `cli("ssh", "register")`. The fake's transport records it, as it recorded the body of run 47395558257, and the second byte is the `0x8f` of the message. The test then asserts `(result.exit_code, [json.loads(sent.content)["title"] for sent in _key_requests(github_api)]) == (0, [_PROJECT_KEY, _PROJECT_KEY])` with the two titles of its own call. Written first, the same test reads `github_api.sent` and fails with the message of the issue.
- **Write the assertion as a whole value.** The test compares the exit code and the list of titles together, as `docs/TESTING.md:111` asks ("An assertion compares whole values"), so a third request to a key endpoint shows as a third title and not as a pass.
- **State the rule in a new capability.** The delta adds `test-double-records`, with the rule of the reading and the rule of the register tests. No capability holds that rule today: `grep -rln "GitHubApiFake\|install_transport" openspec/specs` prints no line, and the two specs that name `github_api` state what the dry run of a register prints (`openspec/specs/command-dry-run-class/spec.md:734`) and which fixture a scaffold asks for (`openspec/specs/new-command-scaffold/spec.md:66`), not what a test may read from the record. The rule is a property of the suite that `docs/TESTING.md:201` already asks of a test: "A test must not depend on a test that runs before it in the same process, since a shard holds only some of the tests."

## Rejected alternatives

- **Give `sent` a per-instance default with `dataclasses.field(default_factory=list)`.** The refine design of the issue body proposes it, but `tests/support/fakes/github.py:279` already sets `self.sent: list[httpx2.Request] = []` in `GitHubApiDouble.__init__`, and `git log -S "self.sent: list[httpx2.Request]" -- tests/support/fakes/github.py` prints `954914e24`: no version of the fake had a class-level list, so there is no default to replace.
- **Clear `sent` in the `github_api` fixture.** The transport is installed at setup (`tests/support/fakes/github.py:491`), so a request of another thread arrives during the test, after any clear, and all five readings stay as they are.
- **Read the last two requests of the record, or start at the first key request.** The order is not fixed: a foreign request takes whichever position of the record its thread reaches, so a slice of the last two keeps it when it arrives last, and a start index at the first key request keeps it when it arrives between the two key POSTs.
- **Record only requests to `api.github.com` in `_handle`.** It fixes every reader at once, but it changes the record of a fake that 49 test files read (`git grep -l "github_api.sent" -- tests | wc -l`) and that the class documents as "the record of every request each receives" (`tests/support/fakes/github.py:272-275`), for a failure the issue names in one file. Acceptance criterion 1 asks that the test read its own bodies, so the change reads them.
- **Skip a body that does not decode as UTF-8.** It would hide a body the test should have read when the request is its own, and it silences the next body of the same kind instead of making the reading exact.

## Risks / Trade-offs

- A request of another thread to one of the two key endpoints still reaches the assertion, as a third title. The change does not make the test blind to that, and the 20 CI runs of criterion 2 would show it. The five readings are the only readers of the record in the file (`grep -n "github_api.sent" tests/crypto/test_ssh.py` prints five lines).
- The new test asserts a helper of a test file and not a behavior of `src/`. That is the check the issue needs: it fails on the current tree with the message of the CI run, so the failure of the issue cannot come back without a red test.
- A test of another file that reads `sent` as its own list keeps the exposure. The change does not reach it, and the count is 48 other files (`git grep -l "github_api.sent" -- tests | wc -l` prints 49, one of them this file); the issue names this file.

## Migration Plan

None. The change touches tests only: no record key, setting, manifest, dependency or stored data changes.
