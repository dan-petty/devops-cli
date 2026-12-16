# Design: #10056

## Context

See `proposal.md` - Why.

The alert of the issue is the slow-burn alert of the rounds SLO. `k8s/devops/monitoring/slos/roadmap-service-rounds.yaml:16-21` gives the SLO: good events are row runs with `result="success"`, valid events are row runs with `result` `success` or `error`, grouped by `repo` and `row`, over 28 days. `src/devops_cli/prometheus/slo_render.py:68-88` runs `sloth generate --default-slo-period 28d` over the four specs and splices the 12 groups between the markers of `k8s/devops/monitoring/prometheus-rules-values.yaml` (`slo_render.py:103-110`); the hook `sloth-render` (`.pre-commit-config.yaml:357-364`) runs the same command with `--write` and fails on drift.

Sloth writes one `page` alert and one `ticket` alert for each SLO, with the labels `sloth_severity: page` and `sloth_severity: ticket` and no `severity` label (`prometheus-rules-values.yaml:1884-1885,1903-1904`). The incident row reads `severity` in `_evaluate_single_alert` (`src/devops_cli/roadmap/incident.py:459`) and matches the `critical` branch (`incident.py:492-508`) and the `warning` branch (`incident.py:509-514`). `_warning_alert_signal` (`incident.py:402-445`) builds the ticket: its summary is the base sentence plus the `summary` annotation of the alert (`incident.py:424`), and its body holds the `description` and `runbook_url` annotations and the labels that `allowlisted_alert_labels` keeps (`incident.py:218-228`).

## Goals / Non-Goals

**Goals:**

- Each of the 8 alerts of the four Sloth SLO groups carries `severity`: `critical` on the page alert, `warning` on the ticket alert.
- The summary of the 2 `RoadmapServiceRounds` alerts names the repository and the row.
- A ticket or an incident of an alert names the `repo`, `row`, `sloth_service`, `sloth_slo` and `sloth_severity` labels in its Labels line.

**Non-Goals:**

- No rounds ticket object, no sweep and no age limit: the Service holds no such object (see `proposal.md` - Feasibility).
- No change to the burn-rate windows, the objective or the event queries of the four SLOs.
- No change to the rows, the lanes or the failure ledger of the Service.
- No restore of the 20-event low-sample guard that #10066 removed (see Open Questions).
- No change to the environment Alertmanager routes, which are in another repository.

## Decisions

- **Set the labels in the Sloth specs, not in the rendered file.** `alerting.page_alert.labels` and `alerting.ticket_alert.labels` of each spec are the only place that survives a render: `slo_render.py:103-110` replaces the whole block between `# BEGIN slo-rules` and `# END slo-rules`, and the hook `sloth-render` fails on drift (`.pre-commit-config.yaml:357-364`). A probe with a spec that sets both labels, rendered by `sloth generate --default-slo-period 28d` (v0.16.0, from the header of its output), printed `severity: critical` beside `sloth_severity: page` and `severity: warning` beside `sloth_severity: ticket`.
- **Keep `sloth_severity` beside `severity`.** The dashboards and the runbook rows name the Sloth label (`k8s/README.md:350-357`, `k8s/devops/dashboards/roadmap-pipeline.json:125`), and the incident row reads `severity` (`incident.py:459`). Both labels stay; no consumer changes.
- **Use `critical` for page and `warning` for ticket.** These are the two values of the `severity` label of the product rules (`prometheus-rules-values.yaml:14-16`), and they are the values that the hand-rendered rules set before #10066 (`git show 3be12056c^:k8s/devops/monitoring/prometheus-rules-values.yaml`, the 4 `RoadmapServiceRounds*` alerts).
- **Name the repository and the row in the rounds summary annotation.** The alert carries `repo` and `row` as series labels, because the recording rule of the SLO groups by them (`prometheus-rules-values.yaml:1736-1738`). The `summary` annotation reaches the ticket summary (`incident.py:424`) and the body (`incident.py:425-433`), and each Alertmanager notification. Only the rounds spec groups by labels (a probe reads the total query of each of the 4 specs), so only its summary names a repository and a row; the other three specs keep the Sloth summary.
- **Add `repo`, `row` and the three `sloth_*` labels to `ALLOWED_ALERT_LABELS`.** The Labels line of the ticket body is the second place that names the row, and the allowlist holds `service` and `slo`, which the Sloth alerts no longer carry (`incident.py:38-54`). Each value still passes `_is_security_class_value` and `sanitize_public_text` (`incident.py:213-228`), so a label with a secret, an RFC 1918 address or a security word stays out of the body.
- **Update the four SLO case files with the rules.** The promtool cases assert the labels and the annotations of each alert (`tests/fixtures/prometheus_rules/slo_roadmap_service_rounds_tests.yaml:19-39`), and `test_promtool_accepts_every_alert_rule` runs them over the rendered groups (`tests/prometheus/test_k8s_monitoring_alerting.py:771-801`). They change in the same pull request as the rules.

## Rejected alternatives

- **Close an open rounds ticket at 3 days in the Service, and measure its age in the alert.** No rounds ticket exists: a probe prints the 18 rows of `DEFAULT_DUE_TABLE` and none is a ticket, `git grep -n "rounds_ticket\|RoundsTicket" -- src/ tests/` finds no line, and the alert reads `devops_cli_service_jobs_total` grouped by `repo` and `row` (`prometheus-rules-values.yaml:1890-1902`). The `3d` of the old alert name is the long window of the ticket burn-rate row (`docs/guidelines/sre.md:68`), not an age. Code for a ticket record and a sweep would serve no consumer.
- **Raise or remove the 3-day burn window.** The window is the ticket row of Table 2 (`docs/guidelines/sre.md:68`) and the alert reported a real burn: for one repository and row, more than 0.93 % of the runs failed over both 6 hours and 3 days. A higher threshold hides a failing row.
- **Post-process the rendered rules to add `severity`.** The hook `sloth-render` rewrites the block from the specs and fails on drift (`.pre-commit-config.yaml:357-364`), so the next render removes a hand edit.
- **Change only `ALLOWED_ALERT_LABELS`, with no summary annotation.** The ticket summary would still read `roadmap-service rounds SLO error budget burn rate is over expected.` and the Alertmanager notification would name no row. The annotation is one line per alert.
- **File the ticket for a Sloth alert by reading `sloth_severity` in `_evaluate_single_alert`.** The incident row reads the `severity` of every alert of the cluster, and the product rules state that each alert rule carries `severity` (`prometheus-rules-values.yaml:14-16`). A second severity field in the incident row would let the 8 SLO alerts differ from the 69 other product alerts and from the environment rules.
- **Restore the 20-event low-sample guard that #10066 removed.** The alert of the incident carried that guard (`git show 3be12056c^:k8s/devops/monitoring/prometheus-rules-values.yaml` line 1653-1663, `and on (repo, row) (... >= 20)`) and still fired, and `docs/guidelines/sre.md:55,72` records the removal as a decision. It is an Open Question, not part of this change.

## Risks / Trade-offs

- **[A page alert of an SLO files a P0 critical incident again.]** → That is trigger 3 of `docs/guidelines/sre.md:87` ("A critical alert, or a node that is not Ready, that fires for 30 minutes or more"), and the behavior that the product had before #10066. The incident now names the repository and the row.
- **[The environment routes of Alertmanager may select on `severity`.]** → The label returns to the value that the old rules set, `critical` for page and `warning` for ticket, so a route that selected the old alerts selects the new ones. This plan does not read the routes, which are in the environment repository.
- **[The summary of the 2 `RoadmapServiceRounds` alerts changes.]** → The 4 SLO case files change in the same pull request, and the promtool run of the tasks checks them with the rules. No dashboard panel reads the summary text: `grep -rn "burn rate is over expected" k8s/devops/dashboards/` finds no line.
- **[A label of an alert that the allowlist now keeps can name a private repository.]** → Each value still passes `_is_security_class_value` and `sanitize_public_text` (`incident.py:213-228`), and the roadmap watches the repositories of `service.repos`, whose names are public in the issue titles.

## Open Questions

- **The low-sample guard.** With the Sloth alerts, a row that runs rarely fires on one failed run: the `onboard` row runs each 14,460 s (`devops_cli.roadmap.run.DEFAULT_DUE_TABLE`), so the 5-minute and the 1-hour windows of a single failed run are 100 % errors and the page alert fires, and the 6-hour and 3-day windows fire the ticket alert. The old renderer required 20 valid events in the window. Sloth v0.16.0 has no option for an event count: a probe of its output holds none. A follow-up item is needed if the owner wants the guard back.
- **Which row burned the budget.** The issue names no repository and no row, and no command of this plan reads the cluster. After the merge, `uv run devops prometheus query 'max by (repo, row) (slo:sli_error:ratio_rate6h{sloth_service="roadmap-service", sloth_slo="rounds"})' --format json` names it. #10219 and #10200 track the failing refine Jobs of dan-petty/devops-cli in the same hours.
