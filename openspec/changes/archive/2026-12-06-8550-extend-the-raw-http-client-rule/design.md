# Design

## Context

The rule `.ast-grep/rules/net-raw-http-client.yml` holds one `all` branch today: the pattern `httpx2.$METHOD($$$ARGS)`, a `not` of the `inside` function named `_build_client` or `_build_async_client`, the `METHOD` regex, `files: ["src/**"]` and `severity: error`.
`sgconfig.yml` names `ruleDirs: .ast-grep/rules` and `testConfigs: testDir .ast-grep/rule-tests`.
The hook `ast-grep-scan` (`.pre-commit-config.yaml:114-124`) runs `uv run --no-sync ast-grep scan --error=unused-suppression --error=no-suppress-all` over `^(src|tests|docs/assets/css/site)/`, and the hook `ast-grep-test` runs `uv run --no-sync ast-grep test --skip-snapshot-tests` when `.ast-grep/` or `sgconfig.yml` changes.

The exemption exists for `src/devops_cli/http/entry.py:122` `_build_client` and `:220` `_build_async_client`, which build the `httpx2` clients of the entry point.
`src/devops_cli/ai/gateway_bench.py:76` and `:107` call `urllib.request.urlopen`, the module imports the standard library only (`:22-32`), and `tests/ai/test_ai_gateway_tune.py:228` fails a third-party import in it.
`SECURITY.md:18` holds the policy statement that the rule expresses.

## Goals / Non-Goals

**Goals:**

- One rule refuses each direct client of `httpx2`, `urllib.request`, `requests`, `http.client` and `urllib3` under `src/`.
- The rule test holds one invalid case for each new call form, one invalid case of a non-`httpx2` call inside `_build_client`, and a valid case for each near miss.
- The two calls of `src/devops_cli/ai/gateway_bench.py` keep a named suppression with its reason, and the check fails when a suppression stops applying.
- `SECURITY.md` names the rule and the one exception.

**Non-Goals:**

- No import resolution, no aliased-import detection and no wrapper-function detection: an ast-grep pattern matches call syntax, and the alternatives block of the issue names that lack.
- No change of `devops_cli.http.entry`, of `http/client.py` or of the behavior of `gateway_bench.py`.
- No second rule, no Ruff rule, no new tool and no new dependency.
- No change of the `files: src/**` scope, of the `severity` or of the `message` of the rule, and no change of the hook entry.

## Decisions

- **Extend the one rule with one `any` list.** One rule id and one suppression id then cover each client, and ast-grep already runs the rule. The final rule:

  ```yaml
  id: net-raw-http-client
  language: python
  severity: error
  files:
    - "src/**"
  message: Raw HTTP client or request call. Build HTTP clients with http_client or async_http_client of devops_cli.http.entry to check egress at the connect.
  rule:
    any:
      - all:
          - pattern: httpx2.$METHOD($$$ARGS)
          - not:
              inside:
                kind: function_definition
                has:
                  field: name
                  regex: '^(_build_client|_build_async_client)$'
                stopBy: end
      - pattern: requests.$METHOD($$$ARGS)
      - pattern: urllib.request.$OPEN($$$ARGS)
      - pattern: http.client.$CONN($$$ARGS)
      - pattern: urllib3.$POOL($$$ARGS)
      - pattern: $OPEN($$$ARGS)
  constraints:
    METHOD:
      regex: '^(Client|AsyncClient|get|post|put|patch|delete|head|request|stream|Session)$'
    OPEN:
      regex: '^(urlopen|build_opener|OpenerDirector)$'
    CONN:
      regex: '^(HTTPConnection|HTTPSConnection)$'
    POOL:
      regex: '^(PoolManager|ProxyManager|HTTPConnectionPool|HTTPSConnectionPool|request)$'
  ```

- **Keep one `constraints` block for the four metavariables.** ast-grep applies a constraint to a metavariable only where a branch binds it, so `METHOD` serves the `httpx2` and the `requests` branches and the other three serve one branch each. `Session` joins `METHOD` for `requests.Session()`; `httpx2.Session` does not exist, so the `httpx2` branch is unchanged in effect. The trial rule test of 18 cases passes with this block.
- **Put the bare `$OPEN($$$ARGS)` branch last in the `any` list.** ast-grep ends its search at the first branch whose pattern matches the node, and a branch whose constraint then fails does not fall through to a later branch. The trial with `ast-grep 0.51.3` reported `conn = http.client.HTTPSConnection(host)` and `pool = urllib3.PoolManager()` as `[Missing] Expect rule net-raw-http-client to report issues, but none found in:` while the bare branch stood fourth, and the scan of `src/` then found nothing. With the bare branch last, the rule test passed all 18 cases and the scan of `src/` reported `src/devops_cli/ai/gateway_bench.py:76:14` and `:107:10` only.
- **Keep the `_build_client` exemption on the `httpx2` branch only.** The entry point builds its `httpx2` client in those two functions, so removing the exemption would fail the hook on maintained code, and applying it to each branch would let a `urllib.request.urlopen` call inside `_build_client` pass. The rule test holds both cases: `httpx2.Client()` inside `_build_client` is valid, and `urllib.request.urlopen(url)` inside `_build_client` is invalid.
- **Keep the `message` and the `files` scope.** The message names the entry point functions for each branch, and `files: src/**` keeps `tests/` out of the guard, where `tests/ai/test_review_finding_losses.py:228` and 5 other lines hold such a call as text or in a script string.
- **Write the reason above the suppression line in `src/devops_cli/ai/gateway_bench.py`.** The file already puts the reason above its `# ast-grep-ignore: no-bare-builtin-raise` line at `:69`, and the form keeps the rule id alone on its line:

  ```python
  # The module runs as source in the gateway pod's python:3.14-slim container, which has no
  # devops-cli package, so it cannot use devops_cli.http.entry (#595).
  # ast-grep-ignore: net-raw-http-client
  with urllib.request.urlopen(url, timeout=timeout) as response:  # nosec B310 # _validate_http_url allows only http and https
  ```

  A trial in a scratch tree reported nothing for a suppression above a `urllib.request.urlopen` call, and `unused-suppression` for the same line with no call, under the flags of the hook.
- **Name the rule and the exception in `SECURITY.md:18`.** The sentence of rule 2 states that `devops_cli.http.entry` builds every outbound request, so it names the rule that holds the statement and the one module that cannot follow it:

  ```text
  The ast-grep rule `net-raw-http-client` of `.ast-grep/rules/` refuses a direct client of `httpx2`, `urllib.request`, `requests`, `http.client` or `urllib3` under `src/`. One module is the exception: `src/devops_cli/ai/gateway_bench.py` calls `urllib.request.urlopen` twice under a named suppression, because `devops ai gateway tune` sends its source into a `python:3.14-slim` container that has no devops-cli package, and its URLs are the backend `api_base` values of the gateway configuration.
  ```

- **Add the new cases to the one rule test file.** The 7 invalid cases are `urllib.request.urlopen(url)`, `urlopen(url)`, `requests.get(url)`, `requests.Session()`, `http.client.HTTPSConnection(host)`, `urllib3.PoolManager()` and a `_build_client` function that returns `urllib.request.urlopen(url)`. The 2 valid cases are `parse_http_list(header)` and `pending_requests.get(key)`. The rule of the tree fails the 7 invalid cases and passes the other 11, so the test is the failing test first.

## Rejected alternatives

- **Add a second ast-grep rule for the four libraries.** One policy would then have two rule ids, two suppression ids and two test files, and a developer would need to know which rule a call breaks. The rule of the tree already holds 28 rules for one `ast-grep-scan` hook (`.ast-grep/rules/`).
- **Use Ruff `TID251` `banned-api` instead of ast-grep.** A trial with `ruff 0.17.6` and the entry `"httpx2.Client".msg` reported `TID251` at the type annotation `def build() -> httpx2.Client:` of a scratch module, and `git grep -n "httpx2\.Client" -- src | wc -l` prints 61 such lines, so the entry flags 61 lines that are not a client call. A module ban on `urllib.request` also reported `TID251` at `from urllib.request import parse_http_list`, which `src/devops_cli/docker/registry.py:17`, `src/devops_cli/github/error_classifier.py:38` and `src/devops_cli/k8s/gitea_doctor.py:27` hold.
- **Apply the `_build_client` exemption to each branch.** A `urllib.request.urlopen` call inside `_build_client` would then evade the rule, and `_build_client` is the function of `src/devops_cli/http/entry.py:122` that a new raw client would most plausibly sit beside.
- **Remove the exemption.** The hook would report the `httpx2.Client` that `src/devops_cli/http/entry.py:122` builds, so the check would fail on maintained code.
- **Give `gateway_bench.py` a global exception in the rule's `ignores:` key.** That key hides a new raw client in the same file, and the rule of `.ast-grep/rules/rich-raw-color-markup.yml:6` shows the key takes a file list with no reason.
- **Move the two calls behind `devops_cli.http.entry`.** The module runs as source in a container that has no devops-cli package (`src/devops_cli/ai/gateway_tune.py:274`, `src/devops_cli/config/defaults.py:175`), and `tests/ai/test_ai_gateway_tune.py:228` fails a third-party import in it.
- **Put the reason after the rule id on one line (`# ast-grep-ignore: net-raw-http-client # reason`).** A trial shows that ast-grep accepts it, but the reason then sits inside the directive that the hook parses, and the file already puts its reason above the line (`src/devops_cli/ai/gateway_bench.py:65-69`).

## Risks / Trade-offs

- A syntax pattern misses an aliased import (`from urllib.request import urlopen as open_url`) and a wrapper function that calls a client. The alternatives block of the issue names that lack, and `SECURITY.md` now names the rule, so a reviewer sees the gap.
- A client library outside the five, such as `aiohttp`, passes the rule until a new branch names it.
- The bare `$OPEN($$$ARGS)` branch reports any call named `urlopen`, `build_opener` or `OpenerDirector`, also a project function of that name. No such function exists in `src/` today (`git grep -n -E "def (urlopen|build_opener|OpenerDirector)" -- src` prints no line).
- `tests/` stays outside the guard, so a test that calls a raw client is not refused. That scope keeps 6 existing test lines, which hold such a call as text or in a script string, out of the check.
- A new raw client in `gateway_bench.py` needs its own suppression with a reason; the hook's `--error=unused-suppression` keeps the two current suppressions honest.

## Migration Plan

None. No setting, record key, manifest or dependency changes.
After the merge, a branch that adds a direct client of the five libraries under `src/` fails the commit hook and the pre-push hook, and `make lint` fails it. A developer then builds the client with `http_client` or `async_http_client` of `devops_cli.http.entry`, or adds `# ast-grep-ignore: net-raw-http-client` with the reason above the call.
