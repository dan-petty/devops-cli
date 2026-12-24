# Proposal

## Why

The quiet-alert close of the incident job leaves open alert issues that must close. `close_quiet_alert_issues` sends `max_over_time(ALERTS{alertname="<name>"}[24h])` (`src/devops_cli/roadmap/incident.py:1248`), which counts `pending` series as an alert and ignores the namespace and node of the issue. Issue #11327 records the result: open issue #10912 has pending samples with no firing sample, open issue #11066 has pending samples with no firing sample, and open issue #10933 has an alert that fires only in other namespaces. The close was introduced by #10577 closed as completed.

## What Changes

- The close query of an alert issue is built from the class marker `<!-- devops-incident-class: warning:<alertname>:ns=<namespace>:node=<node> -->` of the issue body. It always matches `alertname` and `alertstate="firing"`, and adds `namespace` and `node` only when the class key names them.
- A warning class key is parsed with an anchored pattern that accepts safe characters only. An alert name, namespace or node with a quote, a backslash or another character outside the pattern makes the close send no query for the issue and leave it open.
- An issue of another incident class uses the alert name and `alertstate="firing"`, with no `namespace` or `node` matcher, because its class key carries no labelled namespace or node.
- The comment of the close names the full query, including the `alertstate`, `namespace` and `node` matchers.
- The `Watchdog` query stays as the check of the read in `src/devops_cli/roadmap/incident.py:1240`.
- The capability `incident-quiet-alert-close` states the firing state and the class labels in its requirement, and `docs/ROADMAP_WORKFLOW.md:153` states the same rule.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `incident-quiet-alert-close`: the requirement `Close a quiet alert issue` now defines the close query with `alertstate="firing"` and the `namespace` and `node` of the issue class, and defines the rejection of an unsafe class value.

## Impact

- `src/devops_cli/roadmap/incident.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/test_roadmap_incident_close_quiet.py`, `docs/ROADMAP_WORKFLOW.md`.
- An alert issue whose alert has only pending series in 24 hours closes. An issue of namespace A closes when its alert fires only in namespace B and stays open when it fires in namespace A. The close comment names the scoped query. No new dependency or setting.

## Feasibility

**Premise verdict:** holds

The repository shows the gap at `src/devops_cli/roadmap/incident.py:1248`: the close query holds only `alertname`. The `Watchdog` check is at `src/devops_cli/roadmap/incident.py:1240`, and the alert name check is at `src/devops_cli/roadmap/incident.py:1246`. `_warning_alert_signal` builds the class key `warning:<alertname>:ns=<namespace>:node=<node>` at `src/devops_cli/roadmap/incident.py:549-554`, and `_render_incident_body` writes it in the marker `<!-- devops-incident-class: ... -->` at `src/devops_cli/roadmap/incident.py:1042`. The existing `alert_name` reads only the alert name from the `Labels:` line (`src/devops_cli/roadmap/stage/stage_plan_checks.py:157,183-188`), and the close comment hardcodes the old query (`src/devops_cli/lang/en/messages.py:4214-4217`). The snapshot holds open issues #10912, #11066 and #10933, all warning alerts with namespaces in their labels. The live Prometheus samples are in the issue record and were not read in this checkout; the change is proved by offline tests of the query and issue text.

## Existing Tool Considered

The alternatives check of #11327 records verdict `none` and tool `none found`: no open tool or library builds a PromQL selector from the labels of an issue class. The change uses the existing Prometheus query client and builds the query string in the project. The cost to build and keep is about 1,500 tokens and under 1 hour, as the issue refine records. No new dependency. The change deletes no internal code: it replaces the alert-name-only query in `close_quiet_alert_issues` (`src/devops_cli/roadmap/incident.py:1248`) and the hardcoded query text in `incident_closed_quiet_alert` (`src/devops_cli/lang/en/messages.py:4214-4217`).
