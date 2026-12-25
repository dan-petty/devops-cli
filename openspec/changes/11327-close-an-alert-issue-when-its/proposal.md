# Proposal

## Why

The incident step keeps alert issues open that it must close. `close_quiet_alert_issues` sends `max_over_time(ALERTS{alertname="<name>"}[24h])` (`src/devops_cli/roadmap/incident.py:1248`). This query counts a `pending` series as an alert, and it reads all namespaces and nodes. Issue #11327 gives three examples. The alerts of dan-petty/homelab#2193 and dan-petty/homelab#2200 had only `pending` samples. The alert of dan-petty/homelab#2196 fired only in other namespaces.

## What Changes

- The quiet query of each alert issue matches `alertname` and `alertstate="firing"`.
- For a class `warning:<alertname>:ns=<namespace>:node=<node>`, the query also matches the `namespace` and the `node` that the class names. A node can be a host with a port or a URL.
- A namespace or a node that holds the mask `<masked-host>` gives no matcher. The other matchers stay.
- For each other class, such as the class `alert:` of a critical alert, the query matches no other label.
- An unsafe class value, such as a value with a double quote, closes nothing, and the step sends no query for it.
- The comment of the close names the full query. The query for `Watchdog` stays as the check of the read.
- `docs/ROADMAP_WORKFLOW.md` gives the same rule.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `incident-quiet-alert-close`: the close reads the quiet query of the issue. Two new requirements give the matchers of the query and the class values that close nothing.

## Impact

- `src/devops_cli/roadmap/incident.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/security/sanitizer.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/test_roadmap_incident_close_quiet.py`, `docs/ROADMAP_WORKFLOW.md`.
- No new dependency and no new setting. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

`src/devops_cli/roadmap/incident.py:1248` has only the matcher `alertname`. `devops prometheus query` on 2026-12-24 at 20:18 UTC gave these results for 24 hours:

- `ArgoCdApplicationOutOfSync` had 13 series in namespace `argocd`, all `pending`. dan-petty/homelab#2200 was open.
- `KubePodPhaseFailed` had 11 series, all `pending` and all in other namespaces than `devops`. dan-petty/homelab#2193 was open.
- `ContainerMemoryNearLimit` had 5 `firing` series, none in namespace `object-store`. dan-petty/homelab#2196 was closed on that day.

## Existing Tool Considered

The alternatives check of #11327 records the verdict `none`: no tool builds a PromQL selector from the class of an issue. The change edits the query of the project and uses the present Prometheus client. The cost to build and keep it is about 1,500 tokens and less than 1 hour. The change deletes the query with only the alert name (`src/devops_cli/roadmap/incident.py:1248`) and its copy in the comment (`src/devops_cli/lang/en/messages.py:4216`).
