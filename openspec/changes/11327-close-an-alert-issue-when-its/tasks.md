# Tasks

## 1. Close a quiet alert issue with its class selector

Kind: behavior. Reads: `src/devops_cli/roadmap/incident.py`, `src/devops_cli/roadmap/stage/stage_plan_checks.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/test_roadmap_incident_close_quiet.py`, `tests/lang/test_language_catalogs.py`. Changes: `src/devops_cli/roadmap/incident.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/test_roadmap_incident_close_quiet.py`.

- [ ] 1.1 Update and extend `tests/roadmap/test_roadmap_incident_close_quiet.py` before the code change. Change `BODY` at line 19 to the class marker `warning:KubePodNotReady`, and make the `_series` helper accept a predicate over the query so a test can return a series only for queries of another namespace. In `test_a_quiet_alert_issue_is_closed_with_the_query_as_evidence`, assert the sent query and the close comment both hold `max_over_time(ALERTS{alertname="KubePodNotReady",alertstate="firing"}[24h])`. Add parametrized cases for class keys `warning:ContainerMemoryNearLimit:ns=object-store` (query holds `namespace="object-store"` and no `node`), `warning:NodeMemoryHigh:node=node-1` (query holds `node="node-1"` and no `namespace`), `warning:SomeAlert` (only `alertname` and `alertstate="firing"`), and `warning:NodeMemoryHigh:ns=devops:node=node-1` (both labels). Add a test that an issue of namespace `object-store` closes when the fake series predicate matches only `namespace="other"`, and stays open when it matches the issue query. Add parametrized unsafe class keys with a quote and with a backslash in the alert name, namespace and node (`warning:KubePod"NotReady`, `warning:KubePod\\NotReady`, `warning:KubePodNotReady:ns=dev"ops`, `warning:KubePodNotReady:ns=dev\\ops`, `warning:KubePodNotReady:node=node"1`, `warning:KubePodNotReady:node=node\\1`): each sends no query other than `Watchdog`, closes nothing and writes no comment. Add a test that an issue of class `alert:KubePodNotReady:cluster` closes with the query `max_over_time(ALERTS{alertname="KubePodNotReady",alertstate="firing"}[24h])`. Keep the existing condition cases (firing, no watchdog, no marker, closed issue, closing pull, reopened) and the close-after cases passing.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident_close_quiet.py`
- [ ] 1.2 In `src/devops_cli/roadmap/incident.py`, add the class-marker pattern and a frozen target dataclass beside `_QUIET_WINDOW` (line 1188): read the class key from `<!-- devops-incident-class: ... -->`, parse a key that starts with `warning:` with `warning:(?P<alertname>[A-Za-z_][A-Za-z0-9_]*)(?::ns=(?P<namespace>[A-Za-z0-9_.-]+))?(?::node=(?P<node>[A-Za-z0-9_.-]+))?`, and return None for a malformed warning key or a missing marker. For a key that does not start with `warning:`, use `alert_name(body)` with the existing `[A-Za-z0-9_]` check and set no namespace or node. Add a helper that builds `max_over_time(ALERTS{alertname="<name>",alertstate="firing"[,namespace="<ns>"][,node="<node>"]}[24h])` with the present matchers in that order and comma-separated, then use the target in `close_quiet_alert_issues` (lines 1243-1248) in place of the alert-name-only query. Keep the `Watchdog` query at line 1240 unchanged, skip an issue whose target is None before any query, and update the docstring at lines 1228-1235. In `src/devops_cli/lang/en/messages.py` (lines 4214-4217), replace the hardcoded query in `incident_closed_quiet_alert` with a `{query}` placeholder, and pass the built query to `.format(alert=..., query=...)` in `close_quiet_alert_issues` so the comment names the full query.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident_close_quiet.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/incident.py src/devops_cli/lang/en/messages.py`
- [ ] 1.3 Regenerate the generated documents for the changed message and check the language catalogs and the quiet-close test file.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run pytest -n 4 tests/lang/test_language_catalogs.py tests/roadmap/test_roadmap_incident_close_quiet.py`

## 2. Documents state the firing selector

Kind: documents. Reads: `docs/ROADMAP_WORKFLOW.md`. Changes: `docs/ROADMAP_WORKFLOW.md`.

- [ ] 2.1 Update the incident-close sentence at `docs/ROADMAP_WORKFLOW.md:153` so it says that the incident step closes an alert issue when no `firing` series of the alert for the namespace and node of its class existed in the last 24 hours, that pending series do not count, that an unsafe class value closes nothing, and that `Watchdog` still checks the read.
  - Verification: `$ uv run devops docs check`

## 3. Integration checks

Kind: other. Reads: the changed files. Changes: none.

- [ ] 3.1 Run the targeted tests, the type check of the changed modules, the repository lint target and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident_close_quiet.py tests/lang/test_language_catalogs.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/incident.py src/devops_cli/lang/en/messages.py`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 11327-close-an-alert-issue-when-its --strict`

## Workflow follow-up

- Archive the change as the last commit of the pull request, after every task is ticked and the checks pass: `uv run devops openspec archive 11327-close-an-alert-issue-when-its`.
- Pending an agent: after the release that carries this change is deployed, run `uv run devops gh issue list -R dan-petty/devops-cli --state open --search 'in:title "warning alert"' --json number,title --limit 100` and post in one comment on #11327 the list and count of open warning-alert issues: the list holds only issues whose own alert has a firing series in the last 24 hours for the namespace and node of the issue class, and issues with only pending samples or with firing series only in another namespace are closed.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
