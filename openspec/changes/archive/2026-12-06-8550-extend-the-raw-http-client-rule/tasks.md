# Tasks

## 1. The rule test holds each new client form

Kind: behavior. Reads: `.ast-grep/rules/net-raw-http-client.yml`, `.ast-grep/rule-tests/net-raw-http-client-test.yml`, `sgconfig.yml`, `pyproject.toml`. Changes: `.ast-grep/rule-tests/net-raw-http-client-test.yml`.

- [x] 1.1 Add 7 invalid cases and 2 valid cases to `.ast-grep/rule-tests/net-raw-http-client-test.yml`, and keep its 9 existing cases. The invalid cases are `urllib.request.urlopen(url)`, `urlopen(url)`, `requests.get(url)`, `requests.Session()`, `http.client.HTTPSConnection(host)`, `urllib3.PoolManager()` and a `_build_client` function that returns `urllib.request.urlopen(url)`. The valid cases are `parse_http_list(header)` and `pending_requests.get(key)`. The rule of the tree fails the 7 new invalid cases and passes the other 11 cases; task 2.1 makes all 18 pass.
  - Verification: `$ uv run --no-sync ast-grep test --skip-snapshot-tests`

## 2. The rule refuses a direct client of urllib, requests, http.client and urllib3

Kind: behavior. Reads: `.ast-grep/rules/net-raw-http-client.yml`, `src/devops_cli/ai/gateway_bench.py`, `src/devops_cli/http/entry.py`, `.pre-commit-config.yaml`, `tests/ai/test_ai_gateway_tune.py`. Changes: `.ast-grep/rules/net-raw-http-client.yml`, `src/devops_cli/ai/gateway_bench.py`.

- [x] 2.1 Replace the `rule` key of `.ast-grep/rules/net-raw-http-client.yml` with the `any` list of the design: the `httpx2` branch with its `_build_client` and `_build_async_client` exemption, then `requests.$METHOD($$$ARGS)`, `urllib.request.$OPEN($$$ARGS)`, `http.client.$CONN($$$ARGS)`, `urllib3.$POOL($$$ARGS)`, and the bare `$OPEN($$$ARGS)` branch last. Add `Session` to the `METHOD` regex and add the `OPEN`, `CONN` and `POOL` regexes to the one `constraints` block. Keep `files`, `severity` and `message` as they are.
  - Verification: `$ uv run --no-sync ast-grep test --skip-snapshot-tests`
- [x] 2.2 Add the reason comment and the line `# ast-grep-ignore: net-raw-http-client` above the two `urllib.request.urlopen` calls of `src/devops_cli/ai/gateway_bench.py` (at `:76` and `:107` of the tree of this plan), in the form that the design gives. The reason names the `python:3.14-slim` container of the gateway tune and #792. Change no other line of the module, and keep the `# nosec B310` comment of each call.
  - Verification: `$ uv run pre-commit run ast-grep-scan --all-files`
- [x] 2.3 Prove the guard on a scratch module under `src/`: create `src/devops_cli/scratch_http.py` with `urllib.request.urlopen("https://example.com")` at module level and inside `def _build_client()`, run the scan of the hook, read the exit status 1 and `net-raw-http-client` at both calls, and delete the file in the same task, so no scratch file reaches the commit. The command of this task prints the count `2` and leaves no file.
  - Verification: `$ sh -c 'printf "import urllib.request\n\n\ndef _build_client():\n    urllib.request.urlopen(\"https://example.com\")\n\n\nurllib.request.urlopen(\"https://example.com\")\n" > src/devops_cli/scratch_http.py; uv run --no-sync ast-grep scan --error=unused-suppression --error=no-suppress-all src/devops_cli/scratch_http.py | grep -c "net-raw-http-client"; rm -f src/devops_cli/scratch_http.py; ! test -e src/devops_cli/scratch_http.py'`

## 3. The policy names the rule and the exception

Kind: other. Reads: `SECURITY.md`, `src/devops_cli/ai/gateway_tune.py`, `src/devops_cli/config/defaults.py`, `tests/ai/test_ai_gateway_tune.py`. Changes: `SECURITY.md`.

- [x] 3.1 Add the sentence of the design to the paragraph of rule 2 at `SECURITY.md:18`. It names the rule `net-raw-http-client`, the five libraries, `src/devops_cli/ai/gateway_bench.py` as the one exception, and the reason: the module runs as source in a `python:3.14-slim` container that has no devops-cli package, and its URLs are the backend `api_base` values of the gateway configuration.
  - Verification: `$ uv run devops docs check && git grep -q -F "net-raw-http-client" -- SECURITY.md && git grep -q -F "src/devops_cli/ai/gateway_bench.py" -- SECURITY.md`

## 4. The gate of the repository

Kind: other. Reads: `CONTRIBUTING.md`, `docs/TESTING.md`. Changes: none.

- [x] 4.1 Run the full gate over all files and correct each finding that the hooks report. A host whose `ast-grep scan` needs more than the `timeout 10` of the hook `ast-grep-scan` reports exit code 124 with no finding; `uv run --no-sync ast-grep scan --error=unused-suppression --error=no-suppress-all` over the same tree then proves the scan, and no task of this change raises that timeout.
  - Verification: `$ make lint`
- [x] 4.2 Run the test that keeps `src/devops_cli/ai/gateway_bench.py` on the standard library, so the two suppressions change no import.
  - Verification: `$ uv run pytest -n 0 tests/ai/test_ai_gateway_tune.py`
- [x] 4.3 Check the title of the pull request against the paths that the branch changes.
  - Verification: `$ mkdir -p .data/agent/scratch && git diff --name-only origin/main...HEAD > .data/agent/scratch/changed-paths.txt && uv run python -m devops_cli.github.release_title --title "fix(lint): extend the raw HTTP client rule to urllib and requests" --files .data/agent/scratch/changed-paths.txt`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run --no-sync ast-grep test --skip-snapshot-tests` on `main` and post the result in one comment on #8550: 28 rule tests pass, and the case list of `net-raw-http-client` holds 18 cases.
- Pending an agent: after the merge, run `uv run pre-commit run ast-grep-scan --all-files` on `main` and post the result in one comment on #8550: the command exits 0 and reports no finding.
- The rule matches call syntax only, so an aliased import (`from urllib.request import urlopen as open_url`) and a wrapper function stay outside it. The change files no follow-up issue: the alternatives block of #8550 records the lack, and `SECURITY.md:18` names the rule so that a reviewer sees it.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
