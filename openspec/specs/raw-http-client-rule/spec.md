# raw-http-client-rule Specification

## Purpose

How the ast-grep rule `net-raw-http-client` refuses a direct HTTP client under `src/`: the libraries and call forms that it matches, the exemption of the `httpx2` client builders, the two suppressions of the gateway benchmark, and the policy statement of `SECURITY.md` that names the rule and its one exception.

## Requirements

### Requirement: The rule refuses each direct HTTP client library

The rule `.ast-grep/rules/net-raw-http-client.yml` SHALL report a call of `urllib.request.urlopen`, `build_opener` or `OpenerDirector`, a bare `urlopen`, `requests` (a method or `Session`), `http.client.HTTPConnection` or `HTTPSConnection`, `urllib3` (a pool or `request`), and `httpx2` under `src/`.

#### Scenario: Each new call form is reported

- **WHEN** `uv run --no-sync ast-grep test --skip-snapshot-tests` runs the case of each new form: `urllib.request.urlopen(url)`, `urlopen(url)`, `requests.get(url)`, `requests.Session()`, `http.client.HTTPSConnection(host)` and `urllib3.PoolManager()`
- **THEN** the command exits 0 and reports a finding for each case

#### Scenario: The near misses report no finding

- **WHEN** the same command runs the cases `parse_http_list(header)` and `pending_requests.get(key)`
- **THEN** the command exits 0 and reports no finding for either case

#### Scenario: A scratch module under src fails

- **WHEN** a scratch file `src/devops_cli/scratch_http.py` holds `urllib.request.urlopen("https://example.com")` at module level and inside `def _build_client()`, and `uv run --no-sync ast-grep scan --error=unused-suppression --error=no-suppress-all src/devops_cli/scratch_http.py` runs
- **THEN** the command exits 1 and reports `net-raw-http-client` at both calls

#### Scenario: A test module stays out of scope

- **WHEN** `uv run --no-sync ast-grep scan tests` runs the rule, while `tests/ai/test_review_finding_losses.py:228` holds the text `requests.get(...)`
- **THEN** the command reports no `net-raw-http-client` finding, because the rule names `src/**` as its file scope

### Requirement: The client-builder exemption covers the httpx2 branch only

A call of another library inside `_build_client` or `_build_async_client` SHALL be reported, and the `httpx2` client that `devops_cli.http.entry` builds in those two functions SHALL NOT be reported.

#### Scenario: A urllib call inside the client builder

- **WHEN** the rule test runs the case of `urllib.request.urlopen(url)` inside `def _build_client()`
- **THEN** the command exits 0 and reports a finding for that case

#### Scenario: The httpx2 client of the entry point

- **WHEN** the rule test runs the case of `httpx2.Client()` inside `def _build_client()`
- **THEN** the command exits 0 and reports no finding for that case

### Requirement: The gateway bench keeps its two calls under a named suppression

`src/devops_cli/ai/gateway_bench.py` SHALL hold `# ast-grep-ignore: net-raw-http-client` with its reason on the line before each of its two `urllib.request.urlopen` calls, and SHALL import only standard-library modules.

#### Scenario: The hook passes on the repository

- **WHEN** `uv run pre-commit run ast-grep-scan --all-files` runs
- **THEN** the command exits 0 and reports no finding

#### Scenario: A suppression that no longer applies

- **WHEN** a suppression line stays above a call that the module no longer makes, and `uv run --no-sync ast-grep scan --error=unused-suppression --error=no-suppress-all src/devops_cli/ai/gateway_bench.py` runs
- **THEN** the command exits 1 and reports `unused-suppression`

#### Scenario: The module keeps the standard library only

- **WHEN** `uv run pytest -n 0 tests/ai/test_ai_gateway_tune.py` runs
- **THEN** the command exits 0 and its test `test_gateway_bench_imports_only_standard_library` passes

### Requirement: SECURITY.md names the rule and the exception

`SECURITY.md` SHALL name the rule `net-raw-http-client` and `src/devops_cli/ai/gateway_bench.py` as the one exception to the statement that `devops_cli.http.entry` builds every outbound HTTP request, with the reason of the exception.

#### Scenario: The policy names both

- **WHEN** `git grep -n "net-raw-http-client" -- SECURITY.md` and `git grep -n "gateway_bench" -- SECURITY.md` run
- **THEN** both commands exit 0 and each prints a line

#### Scenario: The documentation check passes

- **WHEN** `uv run devops docs check` runs
- **THEN** the command exits 0
