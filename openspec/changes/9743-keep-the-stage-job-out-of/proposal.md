# Proposal: #9743

## Why

The recording rule `service:devops_cli_service_budget_requests_per_limit:ratio` sums the spent and the limit series of `job=~"roadmap-service|roadmap-.+"`, and that regex also matches `job="roadmap-stage"` (#9743). The recorded ratio then holds the budget of the stage Job beside the budget of the Service, although the stage Job keeps a budget of its own that `RoadmapStageGitHubRequestsHigh` watches. `RoadmapServiceGitHubRequestsHigh` reads a share that is not the Service budget alone, which is the opposite of what the plan of #4562 says.

## What Changes

- Both selectors of the ratio rule in `k8s/devops/monitoring/prometheus-rules-values.yaml` gain the second matcher `job!="roadmap-stage"`. RE2 has no negative lookahead, so a second matcher is the form that PromQL accepts.
- The group comment above the recording rules gains one sentence that says the ratio leaves out the stage Job's budget.
- `tests/fixtures/prometheus_rules/roadmap_service_recording_tests.yaml` gains one case: `roadmap-service` spends 250 requests of a limit of 500 and `roadmap-stage` spends 100 of a limit of 100, and the recorded ratio is 0.5. The case fails on the current rule with 0.5833333333333334 and passes with the second matcher. Its comment states the exclusion too.
- The live texts that state the selector change in the same pull request: the two requirements of `openspec/specs/product-monitoring-content/spec.md` and `openspec/specs/roadmap-service-telemetry-dashboard/spec.md`, a scenario of `openspec/specs/roadmap-service-alerts/spec.md`, the Alerts section of `docs/CLUSTER.md` and the Alerting section of `k8s/README.md`. The deltas of this change carry the new spec text, and the archive writes it to `openspec/specs/` as the last commit of the pull request.
- The change carries spec deltas: the selector of a recording rule is behavior that an alert, a dashboard and a runbook read. It is no pure documentation change.
- No check code changes. The issue asks to update the check that enforces the matcher, but that check is not in this tree: #7234 removed it (see Feasibility).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `product-monitoring-content`: "The shared row work series have a recording group" states the second matcher of the budget used ratio, and its selector scenario becomes the new promtool case.
- `roadmap-service-alerts`: "A high request volume warns" gains a scenario that the recorded ratio leaves out the stage Job.
- `roadmap-service-telemetry-dashboard`: "Shared recording rules keep their selector" admits the second matcher on the budget used ratio.

## Impact

- `k8s/devops/monitoring/prometheus-rules-values.yaml`: the two selectors of the ratio rule and one sentence of the group comment.
- `tests/fixtures/prometheus_rules/roadmap_service_recording_tests.yaml`: one case and the comment of the file.
- `k8s/README.md` and `docs/CLUSTER.md`: one sentence each.
- No code under `src/`, no dependency, no workflow, no dashboard and no other manifest. The change fits one pull request.

## Feasibility

Confirmed in this checkout at `018235303` on 2026-12-13, with no request to the cluster and no request to GitHub:

- `promtool, version 3.17.0` runs the group `roadmap-service-recording` with the new case: exit 1 and `got: {__name__="service:devops_cli_service_budget_requests_per_limit:ratio"} 5.833333333333334E-01` on the current rule, and exit 0 with the second matcher on both selectors. So the case fails before the change and passes after it.
- `pint --offline lint k8s/devops/monitoring/prometheus-rules-values.yaml` exits 0 with 6 warnings and 38 information findings, and it exits 0 with the same counts on the file that holds the two changed selectors. The hook `pint` of `.pre-commit-config.yaml:329-336` runs the same command.
- `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` passes 78 tests in 56 s. `test_promtool_accepts_every_alert_rule` (`:572`) writes the group to the rule file that `rule_files` names, beside a copy of the case file, and runs `promtool test rules` on the copy, so the new case reaches the real group.
- **The check that the issue names is not in this tree.** `git grep -n 'ROADMAP_SERVICE_RECORDING_JOB_MATCHER'` prints nothing (exit 1), and `git log --oneline -S 'ROADMAP_SERVICE_RECORDING_JOB_MATCHER' -- tests/prometheus/test_k8s_monitoring_alerting.py` names `f1bacfff8`, "refactor(tests): remove tests that force a version or a setting (#7234)". That commit removed `test_every_alert_rule_selects_only_series_the_stack_serves`, which held the literal matcher and failed a rule that did not match it. `git grep -n -F 'roadmap-service|roadmap-.+' -- src tests` prints one line, the comment of the case file, so no other module, test or command holds the matcher. The change therefore edits no check and adds no test that holds the literal of the manifest: the promtool case is the check that the stage Job's budget stays out, and it fails when the second matcher goes.
- **The live texts that state the selector are 34 lines in 7 files**, by `git grep -n -F 'roadmap-service|roadmap-.+'` outside `openspec/changes/archive/` and this change folder. Each member:
  - `k8s/devops/monitoring/prometheus-rules-values.yaml`, 24 lines: 47 and 49 change (the two selectors of the ratio), the comment at 23 gains one sentence, and the other 21 lines stay, because they are the jobs, suspended, tools, person-cause, decision-point and brain rules and not the budget ratio.
  - `openspec/specs/product-monitoring-content/spec.md`, 3 lines: 30 and 34 change (the requirement and its selector scenario); 151 stays, because it is the person-cause alert.
  - `k8s/devops/dashboards/project-brain.json`, 3 lines: stay, because they are the panels of the brain.
  - `tests/fixtures/prometheus_rules/roadmap_service_recording_tests.yaml`, 1 line: the comment at 5 changes with the case.
  - `openspec/specs/roadmap-service-telemetry-dashboard/spec.md`, 1 line: changes.
  - `k8s/README.md`, 1 line: changes. The issue does not name this file, but it states the selector of each rule of the group, so the acceptance criterion of the issue covers it.
  - `docs/CLUSTER.md`, 1 line (144): changes. The row of `RoadmapServiceGitHubRequestsHigh` at 161 states no selector and already says that the requests of the stage Jobs do not count, so it stays, and the new rule makes that sentence true.
- One more live text states the ratio without the literal: `openspec/specs/roadmap-service-alerts/spec.md:110` says that the alert reads the share of the hourly budget that the Service used. It gains a scenario and no sentence in its description, because the description is 478 characters and `openspec validate roadmap-service-alerts --type spec --strict` exits 1 when a description is above 500 characters (measured with a 618-character description).
- The new case evaluates the group 60 times at 1 minute, under the cap of `MAX_PROMTOOL_ROUNDS` (1,000) of `tests/prometheus/test_k8s_monitoring_alerting.py:237`.

## Existing Tool Considered

The alternatives check of 2026-12-13 in the issue body records the verdict `none`, and it is right: the need is a matcher in the repository's own rule file, so no open tool covers it. The repository already uses the open Prometheus project. `promtool test rules` evaluates the new case offline through `tests/prometheus/test_k8s_monitoring_alerting.py`, `promtool check rules` validates each expression, and `pint --offline lint` checks the rule file as the hook `pint` does. None of them edits the rule or the documents, so the change builds no tool and adds no dependency. The change deletes no internal code: the only code that held the matcher, the test that #7234 removed, is already gone.
