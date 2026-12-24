# Design

## Context

See proposal.md - Why. The constraints that shape the design:

- `close_quiet_alert_issues` sends the `Watchdog` query at `src/devops_cli/roadmap/incident.py:1240`, takes the alert name from `alert_name(body)` at `src/devops_cli/roadmap/incident.py:1245`, rejects a name outside `[A-Za-z0-9_]` at `src/devops_cli/roadmap/incident.py:1246`, and sends `max_over_time(ALERTS{alertname="<name>"}[24h])` at `src/devops_cli/roadmap/incident.py:1248`.
- `_warning_alert_signal` builds the class key as `warning:<alertname>`, then `ns=<namespace>` when the labels hold a namespace, then `node=<node>` when they hold a node (`src/devops_cli/roadmap/incident.py:549-554`). `_render_incident_body` writes the class key in `<!-- devops-incident-class: <class_key> -->` at `src/devops_cli/roadmap/incident.py:1042`. The body also holds `Labels: {dict(safe_labels)}` at `src/devops_cli/roadmap/incident.py:570`.
- The other incident classes carry no labelled namespace or node in their class key: `slo-burn:<slo>` at `src/devops_cli/roadmap/incident.py:627` and `src/devops_cli/roadmap/incident.py:804`, `alert:<alertname>:<node|service|cluster>` at `src/devops_cli/roadmap/incident.py:645`, and `slo-budget:<slo>` at `src/devops_cli/roadmap/incident.py:879`.
- Prometheus exposes the alert state in the `alertstate` label of `ALERTS`, and the repository already filters on it in `src/devops_cli/roadmap/alert_triage.py:84` and `src/devops_cli/roadmap/project_review/sre.py:60`.
- The close comment template hardcodes the old query at `src/devops_cli/lang/en/messages.py:4214-4217`.

## Goals / Non-Goals

**Goals:**

- Close an alert issue only when its own alert has no firing series for its class scope in 24 hours.
- Send no issue query and close nothing when a class value holds a character that can change the PromQL string.
- Name the full query in the close comment and in the specification.

**Non-Goals:**

- Changing the `Watchdog` query or the stage job close from Alertmanager (`src/devops_cli/roadmap/stage/stage_plan_checks.py:191-209`).
- Changing the class key of warning or other incident issues, or their labels.
- Matching namespace or node for incident classes whose class key does not label them.

## Decisions

### D1. Read the warning class key from the class marker

The close reads the class key from the `<!-- devops-incident-class: ... -->` marker. A key that starts with `warning:` is matched against `warning:(?P<alertname>[A-Za-z_][A-Za-z0-9_]*)(?::ns=(?P<namespace>[A-Za-z0-9_.-]+))?(?::node=(?P<node>[A-Za-z0-9_.-]+))?` and the named alert, namespace and node go into the query. A key that does not match, including one with a quote, a backslash, a colon inside a value, a space or an empty part, closes nothing. For another incident class, the close keeps `alert_name(body)` with the existing `[A-Za-z0-9_]` check and builds the query with `alertname` and `alertstate="firing"` only.

- The class key is written in one machine-readable format with labelled `ns=` and `node=` parts (`src/devops_cli/roadmap/incident.py:549-554,1042`).
- The pattern accepts the characters of Kubernetes namespace and node names and of alert names. A masked value with another character sends no query, so no value can end the PromQL string or add a matcher.
- Rejected alternatives are in the next section.

### D2. Build one query and use it in the comment

The query has the form `max_over_time(ALERTS{alertname="<name>",alertstate="firing",namespace="<ns>",node="<node>"}[24h])`, with `namespace` and `node` present only when the class names them, in that order, joined by a comma. The same string is sent to `_has_series` and passed to the close message template. The message template takes `{query}` and keeps `{alert}` for the log and opening sentence.

- The issue requires the comment to name the full query (`#11327` acceptance criteria), and the old template at `src/devops_cli/lang/en/messages.py:4214-4217` can only name the alert-name query.
- The `Watchdog` query stays `max_over_time(ALERTS{alertname="Watchdog"}[24h])` at `src/devops_cli/roadmap/incident.py:1240`, and a missing `Watchdog` series still returns no closed issue as today.

### D3. Keep the other close conditions

The reopen-time check, the closing pull request check, the close-after marker and the `is_incident_body` check stay in the same order and keep their behavior (`src/devops_cli/roadmap/incident.py:1245-1275`).

## Rejected alternatives

- Query only `alertname` and `alertstate="firing"`: it fixes pending samples but leaves the namespace and node gap. `_warning_alert_signal` builds a separate issue for each namespace and node (`src/devops_cli/roadmap/incident.py:550-554`), and open issue #10933 has an alert that fires only in other namespaces, so a firing alert in one namespace keeps its other issues open.
- Regex label matchers such as `namespace=~".*"`: a regex does not select the issue namespace or its node, and it weakens quiet detection. Issue #11327 requires the namespace and node of the class as equal matchers.
- Escape a quote or backslash in the selector instead of rejecting the value: issue #11327 requires that such a value closes nothing, and the class key comes from sanitized alert labels (`allowlisted_alert_labels` at `src/devops_cli/roadmap/incident.py:294-304`, then `_render_incident_body` at `src/devops_cli/roadmap/incident.py:1062`). Rejection is smaller and fails closed.
- Parse `Labels: {dict(safe_labels)}` for namespace and node: that text is a Python dictionary representation written at `src/devops_cli/roadmap/incident.py:570`, and `alert_name` only extracts the alert name (`src/devops_cli/roadmap/stage/stage_plan_checks.py:157,183-188`). The class marker already holds the labelled parts.

## Risks / Trade-offs

- A masked or unusual class value fails the pattern and keeps its issue open until a person or a later fix closes it. This is the required fail-closed behavior for a value that could change the query.
- An incident class other than warning keeps the alert-name-only selector, because its class key has no labelled namespace or node (`src/devops_cli/roadmap/incident.py:627,645,804,879`). Its pending samples stop counting because every query gets `alertstate="firing"`.
- The snapshot does not hold live Prometheus results. The tests double `_has_series` at the boundary and assert the sent query; the post-merge check reads the open alert issues and Prometheus after deployment.

## Open Questions

None.
