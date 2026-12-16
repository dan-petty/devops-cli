# Proposal: warning alert RoadmapServiceRoundsTicket3d (#10056)

## Why

The warning alert `RoadmapServiceRoundsTicket3d` stayed active for 249 minutes on 2026-12-14 (#10056). It is the slow-burn alert of the rounds SLO of `roadmap-service`: for one repository and one row, more than 0.93 % of the row runs failed over 3 days and over 6 hours. The P2 ticket that the incident row filed names neither the repository nor the row, because `ALLOWED_ALERT_LABELS` drops the `repo` and `row` labels of the alert (`src/devops_cli/roadmap/incident.py:38-54`) and the alert summary is the generic Sloth text. So the item cannot name the row that failed.

The same alert is now silent. Since #10066 (`3be12056c`, merged 2026-12-14) the four SLO rule groups are the output of `sloth generate`, and each Sloth alert carries `sloth_severity` and no `severity` label (`k8s/devops/monitoring/prometheus-rules-values.yaml:1884-1885,1903-1904`). The incident row reads `severity` (`incident.py:459,492-514`), so a rounds SLO alert now files no ticket and no incident at all.

## What Changes

- The four Sloth specs under `k8s/devops/monitoring/slos/` set `severity: critical` in `alerting.page_alert.labels` and `severity: warning` in `alerting.ticket_alert.labels`. Each of the 8 rendered SLO alerts then carries `severity` beside `sloth_severity`, as the other 69 alert rules of the product file do (`prometheus-rules-values.yaml:14-16`).
- The `roadmap-service-rounds` spec sets the `summary` annotation of its page alert and of its ticket alert to a text that names `{{$labels.repo}}` and `{{$labels.row}}`. The rounds SLO is the one SLO that groups by `repo` and `row`; the other three group by no label.
- `ALLOWED_ALERT_LABELS` gains `repo`, `row`, `sloth_service`, `sloth_slo` and `sloth_severity`, so the ticket body names the repository, the row and the SLO of the alert.
- `k8s/devops/monitoring/prometheus-rules-values.yaml` is rendered again from the specs with the `sloth-render` hook, and the four SLO promtool case files carry the new labels and summary.
- `docs/guidelines/sre.md` and the Alerting table of `k8s/README.md` state the `severity` of each Sloth SLO alert and the repository and row in the rounds summary.

The Proposed design of the issue asks for a Service that closes an open rounds ticket at 3 days, an alert rule that measures the age of the oldest open rounds ticket, and a rule that excludes closed tickets. No such ticket object exists in this tree (see Feasibility), so this change writes no code for it. The failing row that burned the budget is not in the issue; #10219 and #10200 track the failing refine Jobs of dan-petty/devops-cli in the same hours, and they are related items that this change does not close.

The change alters the product alert rules, which are a manifest, and the body of an incident ticket, which a consumer reads, so it carries a spec delta. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `product-monitoring-content`: a new requirement gives the `severity` of each Sloth SLO alert, and a new requirement gives the repository and the row in the summary of the rounds SLO alert.
- `roadmap-incident`: "Allowed alert labels" names `repo`, `row`, `sloth_service`, `sloth_slo` and `sloth_severity`, and its scenarios cover the ticket of a rounds SLO warning alert.

## Impact

- `k8s/devops/monitoring/slos/roadmap-service-rounds.yaml`, `runner-jobs-duration.yaml`, `llm-gateway-requests.yaml` and `llm-gateway-latency.yaml`, and the rendered `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- `src/devops_cli/roadmap/incident.py` (`ALLOWED_ALERT_LABELS`).
- `tests/fixtures/prometheus_rules/slo_roadmap_service_rounds_tests.yaml`, `slo_runner_jobs_duration_tests.yaml`, `slo_llm_gateway_requests_tests.yaml`, `slo_llm_gateway_latency_tests.yaml` and `tests/roadmap/test_roadmap_incident.py`.
- `docs/guidelines/sre.md` and the Alerting table of `k8s/README.md`.
- A page alert of an SLO files a P0 critical incident again and a ticket alert files a P2 ticket again, as they did before #10066; the ticket now names the repository and the row.
- No dependency, no setting, no command and no cluster manifest other than the product rules.

## Feasibility

Confirmed in this checkout at devops-cli 0.370.5 (`origin/main` at `e7a4d9dc5`) on 2026-12-16 with the probes below. No command of this plan reads GitHub or the cluster.

- **The alert of the issue no longer exists in this tree.** `git grep -n RoadmapServiceRoundsTicket3d -- k8s/` finds no line. `git show 3be12056c^:k8s/devops/monitoring/prometheus-rules-values.yaml` holds `- alert: RoadmapServiceRoundsTicket3d` with `labels: severity: warning` over the series labels `service: roadmap-service` and `slo: rounds`, which are the labels of the issue. `3be12056c` (#10066, committed 2026-12-14T22:30Z) replaced the four hand-rendered alerts with `sloth generate` output, and the rules now hold `RoadmapServiceRounds` with `sloth_severity: page` and `sloth_severity: ticket` (`prometheus-rules-values.yaml:1871,1890`). The timeline of the issue ends at 2026-12-14T20:35Z, before that commit, so the incident ran on the old rules.
- **The Service holds no rounds ticket.** A probe prints the 18 rows of `devops_cli.roadmap.run.DEFAULT_DUE_TABLE` (`recover`, `metrics`, `implement`, `watch`, `retitle`, `stage`, `cleanup`, `open`, `release_comments`, `redeliver`, `onboard`, `incident`, `inherit`, `github_status`, `cloudflare_status`, `intake`, `refine`, `alternatives`), and `git grep -n "rounds_ticket\|RoundsTicket" -- src/ tests/` finds no line. The alert reads `devops_cli_service_jobs_total` grouped by `repo` and `row` (`k8s/devops/monitoring/slos/roadmap-service-rounds.yaml:18-19`), and no series holds the age of a ticket. The three requirements of the Proposed design have no object to change, so this plan writes no compensating code for them.
- **The ticket of this incident names no repository and no row.** A probe of `evaluate_alertmanager_triggers` with the labels of the old alert (`alertname`, `service`, `slo`, `severity: warning`, `repo`, `row`) and `startsAt` 249 minutes before the run returns one `warning_alert` signal with the summary `Warning alert \`RoadmapServiceRoundsTicket3d\` active for 249 min (>= 15 min).` and the details `Labels: {'alertname': 'RoadmapServiceRoundsTicket3d', 'service': 'roadmap-service', 'severity': 'warning', 'slo': 'rounds'}`. That is the line of the issue body, and it holds no `repo` and no `row`.
- **A Sloth SLO alert files no ticket and no incident.** The same probe with the labels that the rules of this tree give `RoadmapServiceRounds` (`alertname`, `sloth_id`, `sloth_service`, `sloth_slo`, `sloth_severity: ticket`, `repo`, `row`) returns no signal. `_evaluate_single_alert` reads `severity` (`incident.py:459`) and the branches of `critical` (`incident.py:492-508`) and `warning` (`incident.py:509-514`) do not match an empty value. A probe over the product rule file counts 77 alert rules, and 8 of them carry no `severity` label: the 8 alerts of the four `sloth-slo-alerts-*` groups.
- **Sloth v0.16.0 renders the labels and the summary of each alert.** A probe spec with `alerting.page_alert.labels.severity: critical`, `alerting.ticket_alert.labels.severity: warning` and one `summary` annotation per alert, rendered with `sloth generate --default-slo-period 28d` (the `sloth` command of the environment, whose output header reads `Code generated by Sloth (v0.16.0)`), gives `severity: critical` beside `sloth_severity: page`, `severity: warning` beside `sloth_severity: ticket`, the summary of the spec, and the Sloth default `title`.
- **One SLO groups by `repo` and `row`.** `roadmap-service-rounds.yaml:19` groups its total query by `(repo, row)`. The total queries of `runner-jobs-duration.yaml`, `llm-gateway-requests.yaml` and `llm-gateway-latency.yaml` group by no label, so their alerts carry no `repo` and no `row` and keep the Sloth summary.
- **The failing row is not in the issue.** The issue names no repository and no row, and no command of this plan reads the cluster. The timeline holds `RoadmapServiceJobsFailing` for the refine lane of dan-petty/devops-cli in the same hours (#10200, split to #10219). That is a related item, not part of this change.

The re-scope is the label and annotation set of the Sloth SLO alerts and the label allowlist of the incident row.

## Existing Tool Considered

The alternatives check in the issue body of 2026-12-15 gives the verdict `none`: its 3 searches found no open tool for this internal rounds alert. The need is the label and annotation set of the Sloth-generated rules and the label allowlist of the incident row, which live in this repository. Sloth v0.16.0, the open tool that already renders the SLO rules through `src/devops_cli/prometheus/slo_render.py`, covers the alert labels and annotations through `alerting.page_alert` and `alerting.ticket_alert`; the probe in Feasibility shows it. The change adds no dependency and deletes no internal code. Its written cost is 4 spec blocks of about 6 lines, 5 names in one constant and 4 case files: about 1 hour of agent time to build and test, and no upkeep beyond the review of a new SLO spec.
