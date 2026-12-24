# Design

## Context

- `_warning_alert_signal` writes the class key `warning:<alertname>`, then `ns=<namespace>` and `node=<node>` when the alert has these labels (`src/devops_cli/roadmap/incident.py:549-554`). `_render_incident_body` writes the key in the marker `<!-- devops-incident-class: <class_key> -->` (`src/devops_cli/roadmap/incident.py:1042`).
- The label `node` is not always a node name. The live alert `TargetDown` puts the scrape address in it. On 2026-12-24, 20 `TargetDown` series of 24 hours had a node with a port, and 2 such series fired in 30 days.
- `allowlisted_alert_labels` replaces a private host with `<masked-host>` (`src/devops_cli/roadmap/incident.py:294-304`, `src/devops_cli/security/sanitizer.py:450`). A private address with a port becomes `<masked-host>:8443`.
- Three other classes have an alert name in the body: `alert:<alertname>:<node, service or cluster>` (`src/devops_cli/roadmap/incident.py:645`), `slo-burn:<slo>` (`:627`, `:804`) and `ci-job-time:<workflow>:<job>:<branch>` (`:515`). These keys have no part `ns=` or `node=`.

## Goals / Non-Goals

**Goals:**

- Close an alert issue when the alert of its class did not fire for 24 hours.
- Close no issue whose alert fires.

**Non-Goals:**

- No change of the `Watchdog` query (`src/devops_cli/roadmap/incident.py:1240`), of a class key or of the close by the stage job.
- No change of the other conditions of the close: the reopen time, the open pull request and the close-after marker (`src/devops_cli/roadmap/incident.py:1250-1260`).

## Decisions

### D1. The class marker gives the namespace and the node

`alert_name(body)` and its check for `[A-Za-z0-9_]` stay the source of the alert name for all classes. For a class key that starts with `warning:`, the full key must match this pattern:

```text
warning:[A-Za-z0-9_]+(?::ns=(?P<namespace>(?:[A-Za-z0-9_.-]|<masked-host>)+))?(?::node=(?P<node>(?:[A-Za-z0-9_.:-]|<masked-host>)+))?
```

- The node accepts a colon. The parse stays exact, because the node is the last part of the key, a namespace accepts no colon and no value accepts `=`.
- No accepted character can end a quoted PromQL string. A key with a quote, a backslash or another character does not match. Then the step sends no query and the issue stays open.
- The query does not take the alert name from the class key. The key holds the default name `Alert` (`src/devops_cli/roadmap/incident.py:549`) when the job drops the real name, and a query for `Alert` gives no series. The line `Labels:` then has no `alertname`, so `alert_name(body)` gives None and the issue stays open.

### D2. A masked value gives no matcher

When the namespace or the node holds `<masked-host>`, the query leaves out that one matcher. The query is then wider. A wider query can keep an issue open longer, but it cannot close an issue whose alert fires. `CONST_MASKED_HOST` in `src/devops_cli/config/constants.py` holds the mask, because the sanitizer and the incident job both use it.

### D3. One query for the read and for the comment

`max_over_time(ALERTS{alertname="<name>",alertstate="firing",namespace="<ns>",node="<node>"}[24h])` holds the matchers in this order, without the ones that D1 and D2 leave out. The step sends this text and gives the same text to the comment.

## Rejected alternatives

- Add only `alertstate="firing"`: `ContainerMemoryNearLimit` had 5 `firing` series in other namespaces on 2026-12-24. The issue of namespace `object-store` then stays open.
- Send the masked value as a matcher: no series has the label value `<masked-host>:8443`. The query gives no series and closes an issue whose alert fires.
- Refuse a node with a port or a masked value: the issue of a `TargetDown` alert then never closes. The present query closes it (`src/devops_cli/roadmap/incident.py:1246-1248`).
- Escape a quote or a backslash: #11327 asks that such a value closes nothing.
- Read the namespace and the node from the line `Labels:`: this line is the text of a Python dictionary (`src/devops_cli/roadmap/incident.py:570`). The class marker already names the two parts.

## Risks / Trade-offs

- An issue with a masked node stays open while the alert fires for another node of its namespace.
- An issue of a critical alert stays open while the alert fires for another node. Its class key does not say if the last part is a node or a service.
- An IPv6 address in brackets does not match the pattern, so a person must close its issue. On 2026-12-24, no namespace and no node of the 19,445 `warning` series of 30 days had a character outside the pattern.

## Open Questions

None.
