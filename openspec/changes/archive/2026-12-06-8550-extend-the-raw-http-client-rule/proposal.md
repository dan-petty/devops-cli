# Proposal: #8550

## Why

`SECURITY.md:18` states that `devops_cli.http.entry` builds every outbound HTTP request, and that the egress transport of `devops_cli.http.client` checks each one at the connect (#8550).
The ast-grep rule `net-raw-http-client` (`.ast-grep/rules/net-raw-http-client.yml`, which the hook `ast-grep-scan` runs at `.pre-commit-config.yaml:114-124`) holds that statement for the calls of `httpx2` under `src/` only.
So a new direct client of `urllib.request`, `requests`, `http.client` or `urllib3` passes every check and skips the SSRF guard, and `src/devops_cli/ai/gateway_bench.py:76` and `:107` already call `urllib.request.urlopen`.

## What Changes

- The rule `net-raw-http-client` matches each direct client of the four libraries under `src/`: `urllib.request.urlopen`, `build_opener` and `OpenerDirector`, a bare `urlopen`, `requests.<method>` and `requests.Session`, `http.client.HTTPConnection` and `HTTPSConnection`, and `urllib3.PoolManager`, `ProxyManager`, `HTTPConnectionPool`, `HTTPSConnectionPool` and `request`.
  The rule holds one `any` list, so one rule id and one suppression id cover each client, and the existing `httpx2` branch keeps its `_build_client` and `_build_async_client` exemption.
- `src/devops_cli/ai/gateway_bench.py` keeps its two `urllib.request.urlopen` calls with `# ast-grep-ignore: net-raw-http-client` and the reason on the line before each call.
  The module cannot import `devops_cli.http.entry`: `devops ai gateway tune` sends its source into a `python:3.14-slim` container (`src/devops_cli/config/defaults.py:175`) through `inspect.getsource(gateway_bench)` (`src/devops_cli/ai/gateway_tune.py:274`), and `tests/ai/test_ai_gateway_tune.py:228` keeps its imports to the standard library.
  The hook runs with `--error=unused-suppression`, so a suppression that no longer applies fails the check.
- `.ast-grep/rule-tests/net-raw-http-client-test.yml` holds one invalid case for each new call form, an invalid case of a `urllib.request.urlopen` call inside `_build_client`, and the valid near misses `parse_http_list(header)` and `pending_requests.get(key)`.
- `SECURITY.md:18` names the rule `net-raw-http-client` and `src/devops_cli/ai/gateway_bench.py` as the one exception, with its reason.

The change carries a spec delta because the hook `ast-grep-scan` is a gate that a consumer observes: it refuses a commit and it fails the pre-push check of a branch.
The change fits one pull request.

## Capabilities

### New Capabilities

- `raw-http-client-rule`: the clients that the rule `net-raw-http-client` refuses under `src/`, the call forms that it matches, the `httpx2` exemption of the client builders, the two suppressions of `src/devops_cli/ai/gateway_bench.py`, and the statement of `SECURITY.md` that names the rule and the exception.

### Modified Capabilities

None.
No living requirement states which calls the rule matches, so the change adds requirements and modifies none.

## Impact

- `.ast-grep/rules/net-raw-http-client.yml`: the `rule` becomes one `any` list, and `constraints` holds one regex for each of the metavariables `METHOD`, `OPEN`, `CONN` and `POOL`.
- `.ast-grep/rule-tests/net-raw-http-client-test.yml`: 7 invalid cases and 2 valid cases are added.
- `src/devops_cli/ai/gateway_bench.py`: the reason comment and the suppression line are added above the calls at `:76` and `:107`, with no change of behavior.
- `SECURITY.md:18`: one sentence names the rule and the exception.
- No setting, record key, message, manifest, dependency or prompt changes, and no code of `src/` other than the two comments.
- A new direct client of these four libraries under `src/` fails `ast-grep-scan` at the commit, at the push and in `make lint`.
- A test that holds such a call stays out of scope: the rule keeps `files: src/**`, and the trial scan of `tests/` reports 0 findings.

## Feasibility

- `uv run --no-sync ast-grep --version` prints `ast-grep 0.51.3`, the pin of `pyproject.toml:140` (`ast-grep-cli==0.51.3`).
- A trial of the extended rule of this plan run over `src/` reports exactly 2 findings: `src/devops_cli/ai/gateway_bench.py:76:14` and `src/devops_cli/ai/gateway_bench.py:107:10`, and 0 findings in `tests/`.
  The issue names `:74` and `:105` at `26990555a`; the two calls sit at `:76` and `:107` because #8504 merged (`241bf02cf`, the `noqa: TID251` line at `:31` and its comment lines).
- The census of the guard: `git grep -n "urllib.request" -- src` prints 7 lines in 4 modules, `git grep -n -e "^import requests" -e "^from requests" -e "^import urllib3" -e "^from urllib3" -e "^import http\.client" -e "^from http\.client" -- src` prints 1 line, and the extended rule reports 2 calls.
  Each member is decided: `src/devops_cli/ai/gateway_bench.py` keeps its 2 calls under the two suppressions (restricted); `src/devops_cli/docker/registry.py:17`, `src/devops_cli/github/error_classifier.py:38` and `src/devops_cli/k8s/gitea_doctor.py:27` import `parse_http_list` and `parse_keqv_list` and call no client, so no branch of the rule matches them and they need no ignore (allowlisted by the pattern); `src/devops_cli/ai/client/models.py:11` imports the `responses` table of `http.client` and calls no connection class, so no branch matches it either.
- A trial rule test with the 18 cases of this plan run passes with the extended rule, and fails 7 cases with the rule of the tree, so the new cases are the proof.
- The trial of the extended rule reported `conn = http.client.HTTPSConnection(host)` and `pool = urllib3.PoolManager()` as unmatched while the bare `$OPEN($$$ARGS)` branch stood before their branches, and matched both once it stood last. The design records that order.
- The suppression form was proven in a scratch tree: a `# ast-grep-ignore: net-raw-http-client` line above a `urllib.request.urlopen` call reports nothing, and the same line with no call reports `unused-suppression`.
- `uv run --no-sync ast-grep test --skip-snapshot-tests` passes 28 rules before the change.
- `uv run --no-sync ruff --version` prints `ruff 0.17.6`. A trial with a `banned-api` entry for `httpx2.Client` reports the type annotation, and `git grep -n "httpx2\.Client" -- src | wc -l` prints 61 such lines. A `banned-api` entry for `urllib.request` reports `from urllib.request import parse_http_list`.
- Not confirmed: the hook run of the extended rule over the whole tree, the edited `SECURITY.md` line against `uv run devops docs check`, and the release title check. Each is a task of this change, and each command exists on the tree (`make lint`, `uv run devops docs check`, `uv run python -m devops_cli.github.release_title`).
- The hook `ast-grep-scan` of `make lint` stopped at the `timeout 10` of its entry with exit code 124 on the host of this plan run: `uv run --no-sync ast-grep scan --error=unused-suppression --error=no-suppress-all` over the tracked Python and CSS files of the hook exited 0 in 12.8 s. The change adds no Python file, so the hook reads the same tree with and without it, and no task of this change raises that timeout, which lives in `.pre-commit-config.yaml`.

## Existing Tool Considered

ast-grep (https://github.com/ast-grep/ast-grep, MIT, last activity 2026-12-04) is the tool in use: the repository runs `ast-grep-cli==0.51.3` (`pyproject.toml:140`), holds the rule `net-raw-http-client` and the other 27 rules of `.ast-grep/rules/`, and runs them in the hook `ast-grep-scan` (`docs/TESTING.md:268`).
The change extends that rule and adds no tool and no scanner.
Its cost is about 30 lines of rule, rule test and text: 0.05 M tokens and 30 minutes to build and keep.
The alternatives check of the issue body names what ast-grep lacks: it resolves no import, so an aliased import or a wrapper function stays outside a pattern, and a pattern matches call syntax and not the resolved symbol. The change accepts those lacks and names the rule in `SECURITY.md`, so a reviewer sees the gap.
The change deletes no internal code: the rule, its test file and the two calls stay. It replaces the one `pattern` line of the `httpx2` branch with that line inside an `all` branch, and it edits the description of `SECURITY.md:18`.
