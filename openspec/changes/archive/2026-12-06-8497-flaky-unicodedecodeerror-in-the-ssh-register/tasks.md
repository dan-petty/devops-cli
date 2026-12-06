# Tasks

## 1. Reproduce the failure, then read the requests of the key endpoints

Kind: other. Reads: `tests/crypto/test_ssh.py` (lines 500 to 545, 730 to 935, 1005 to 1030, 1285 to 1310), `tests/support/fakes/github.py` (lines 272 to 310 and 461 to 500), `src/devops_cli/http/entry.py` (lines 253 to 275), `openspec/changes/8497-flaky-unicodedecodeerror-in-the-ssh-register/design.md`. Changes: `tests/crypto/test_ssh.py`.

- [x] 1.1 Add `import httpx2`, `from devops_cli.http.egress import EgressLevel` and `from devops_cli.http.entry import http_client` to the imports, the module-level `_KEY_ENDPOINTS = ("/user/keys", "/user/ssh_signing_keys")` above `_accept_keys`, and the test `test_register_reads_no_body_of_a_request_to_another_endpoint` after `test_register_titles_a_key_with_its_own_prefix_or_with_the_prefix_of_the_project`. The test takes `key_dir_of_three_projects`, `cli`, `github_api` and `monkeypatch`, changes into the key directory, calls `_accept_keys(github_api)`, posts `b"\x0a\x8f\x01"` with the header `Content-Type: application/x-protobuf` to `https://collector.example.com/v1/traces` through `http_client(EgressLevel.PRIVATE)`, runs `cli("ssh", "register")`, and asserts `(result.exit_code, [json.loads(sent.content)["title"] for sent in github_api.sent]) == (0, [_PROJECT_KEY, _PROJECT_KEY])`. Its docstring names the record of the fake and the thread of another test that reaches it
  - Verification: `$ uv run pytest -n 0 tests/crypto/test_ssh.py -k register_reads_no_body_of_a_request_to_another_endpoint` fails on the base with `UnicodeDecodeError: 'utf-8' codec can't decode byte 0x8f in position 1: invalid start byte`
- [x] 1.2 Read the record by endpoint. Use `_KEY_ENDPOINTS` in `_accept_keys` in place of its literal tuple, add `_key_requests(github_api: GitHubApiFake) -> list[httpx2.Request]` above `_accept_keys` returning the requests of `github_api.sent` whose `url.path` is in `_KEY_ENDPOINTS`, and read the five sites through it: `last_title` at `:533` takes `_key_requests(github_api)[-1]`, the assertions at `:887` and `:918` and the list at `:1022` decode `_key_requests(github_api)`, and `:1300` compares `f"{sent.method} {sent.url.path}"` over it. The test of 1.1 reads through the helper too
  - Verification: `$ uv run pytest -n 4 tests/crypto/test_ssh.py` passes
- [x] 1.3 Check that one helper is the only reader of the record in the file
  - Verification: `$ git grep -c "github_api.sent" -- tests/crypto/test_ssh.py` prints `tests/crypto/test_ssh.py:1`

## 2. Check the file, the shard and the change

Kind: other. Reads: `Makefile`, `.pre-commit-config.yaml`, `openspec/changes/8497-flaky-unicodedecodeerror-in-the-ssh-register/design.md`. Changes: none.

- [x] 2.1 Run the hooks of the repository over the changed file
  - Verification: `$ uv run pre-commit run --files tests/crypto/test_ssh.py` passes
- [x] 2.2 Run the shard that holds the test, as the job `test-shard` of CI runs it
  - Verification: `$ make test SHARD=5 SHARDS=6` passes
- [x] 2.3 Validate the change
  - Verification: `$ openspec validate 8497-flaky-unicodedecodeerror-in-the-ssh-register --strict` prints `Change '8497-flaky-unicodedecodeerror-in-the-ssh-register' is valid` and the note that the change sets `skip_specs`, and nothing else
- [x] 2.4 Run the full gate of the repository
  - Verification: `$ make lint` passes

## Workflow follow-up

- Pending an agent: after the merge, confirm that the shard that holds the test passed 20 runs in a row: `uv run devops gh api "repos/dan-petty/devops-cli/actions/workflows/ci.yml/runs?branch=main&per_page=20" -q '[.workflow_runs[].conclusion] | group_by(.) | map({conclusion: .[0], count: length})'` prints `[{"conclusion":"success","count":20}]`, and post that line in one comment on the item. A run of `ci.yml` on `main` concludes `success` only when its shard job passed, and the filter of a plan-only run applies to pull requests only.
- Pending an agent: #8495 names the same test, the same file and the same line, so one of the two items is closed as not planned naming the other. Check it with `uv run devops gh issue view 8495 --json state -q '.state == "CLOSED"'`: it prints `true` when #8495 is the one closed, and post that line in one comment on the item.
