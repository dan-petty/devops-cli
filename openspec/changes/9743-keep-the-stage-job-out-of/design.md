# Design

## Context

See `proposal.md` for the defect and its evidence. Five facts of this tree shape the approach:

- The ratio rule and its comment are in the group `roadmap-service-recording` of `k8s/devops/monitoring/prometheus-rules-values.yaml`. The comment at `:20-29` says each rule matches `job=~"roadmap-service|roadmap-.+"`, and the ratio rule at `:45-49` sums `devops_cli_service_budget_spent_requests` and `devops_cli_service_budget_limit_requests` with that matcher.
- The stage Job has no budget of its own. A stage process installs the shared windows of its installation (`install_shared_windows`, `src/devops_cli/roadmap/shared_state.py:408`), builds its limit from `service.github_requests_per_hour` (`request_limits_from_settings`, :402) and sets `devops_cli_service_budget_spent_requests` to the spent count of the installation-wide window (:278 and :288) and `devops_cli_service_budget_limit_requests` to the same limit (:251). `git grep -n 'github_requests_per_hour' -- src` finds no setting `roadmap.stage.github_requests_per_hour`. `docs/CLUSTER.md:162` calls it "the shared budget that a stage pod reports". So the series of `job="roadmap-stage"` is a second reading of the shared budget, set only when the stage pod takes or holds a place, and `RoadmapStageGitHubRequestsHigh` (`k8s/devops/monitoring/prometheus-rules-values.yaml`) divides the stage requests by that shared limit.
- `tests/prometheus/test_k8s_monitoring_alerting.py:613` (`test_promtool_accepts_every_alert_rule`) writes each group to the rule file that the case file names, copies the case file beside it, and runs `promtool test rules`. `MAX_PROMTOOL_ROUNDS` at `:237` caps a case at 1,000 evaluations of its group.
- The matcher literal is in 34 lines of 7 files outside `openspec/changes/archive/`. The two requirements that state it as the selector of the ratio are in `openspec/specs/product-monitoring-content/spec.md:30-34` and `openspec/specs/roadmap-service-telemetry-dashboard/spec.md:33`. The runbook sentences are `docs/CLUSTER.md:144` and `k8s/README.md:235`.
- No check of this tree enforces the matcher. `git grep -n 'ROADMAP_SERVICE_RECORDING_JOB_MATCHER'` prints nothing, and `git log -S` names `f1bacfff8` (#7234), which removed the test that held it. So a rule with a second matcher fails no test today, and nothing fails when the second matcher goes.

## Goals / Non-Goals

**Goals:**

- The recorded ratio holds the readings of the Service and of its `roadmap-<row>` pods, and no series of job `roadmap-stage`, so a stage pod that reports an older or newer reading of the shared window does not move the ratio.
- A promtool case fails on the rule of today and passes on the rule of this change, so the exclusion has a proof that runs offline.
- Each live text that states the selector states the second matcher, and the runbook sentence of `RoadmapServiceGitHubRequestsHigh` becomes true.
- No live text that this change touches says that a stage Job keeps a budget of its own or names the setting `roadmap.stage.github_requests_per_hour`, which does not exist.

**Non-Goals:**

- No change of the other recording rules. The jobs, suspended, tools, person-cause, decision-point and brain rules keep their selector, because they divide no limit and the issue names the ratio only.
- No change of a threshold, of an alert expression, of a dashboard or of a series name. The recorded name stays `service:devops_cli_service_budget_requests_per_limit:ratio`, so a panel or a silence that names it keeps working.
- No test that asserts the matcher literal. #7234 removed such tests by owner decision, and `openspec/config.yaml` says a scenario of a manifest names a validator command and never a test that reads the file.
- No code under `src/`, no dependency and no new command.

## Decisions

1. **Add the second matcher `job!="roadmap-stage"` to both selectors of the ratio rule, after `job=~"roadmap-service|roadmap-.+"`.** Both sides of the division need it: with the spent side alone, the limit would still hold the stage Job's limit and the ratio would fall; with the limit side alone, it would rise. The matcher keeps the row pods in the sum, because `roadmap-<row>` is not `roadmap-stage`, and it needs no edit when a row is added. `promtool check rules` accepts the expression, and `pint --offline lint` reports the same 7 warnings and 36 information findings as on the rule of today.

2. **Add one sentence to the group comment, and correct the two comments of the stage alerts.** The comment at `:23-24` says each rule matches the old matcher, so the ratio rule's second matcher would contradict it. The sentence sits on one line: `The budget used ratio leaves out the reading of the stage Job (job roadmap-stage, #4559), which reports the same shared window.` The comment of `RoadmapServiceGitHubRequestsHigh` (`:242-243`) says that the stage Job keeps a budget of its own, and the comment of `RoadmapStageGitHubRequestsHigh` (`:252-254`) names the setting `roadmap.stage.github_requests_per_hour`. Both are false by the evidence above, so both change to say that a stage pod reports the shared budget of `service.github_requests_per_hour`.

3. **The case is `roadmap-service` spent 250 of a limit of 500 beside `roadmap-stage` spent 450 of a limit of 500, at 1 minute for 61 samples, evaluated at 60 minutes.** The two limits are equal, as they are in the cluster, and the stage reading of the spent count is later than the Service reading. A sum of the two series gives 0.7 and the Service alone gives 0.5. A rule that dropped only the stage spent series would give 0.25, and one that dropped only the stage limit series would give 1.4, so the case fails on either partial edit too. The 500 is the default `service.github_requests_per_hour` that the comment at `:235-236` names. The shape follows the first case of the file (`tests/fixtures/prometheus_rules/roadmap_service_recording_tests.yaml:21-63`): `x61` at `interval: 1m`, one `promql_expr_test` at `eval_time: 60m`, and no `alert_rule_test`, because the case proves the recorded series. The case makes 60 evaluations, under `MAX_PROMTOOL_ROUNDS`.

4. **The case comes first and the rule second.** On the rule of today the case exits 1 with `got: ... 7E-01`; with the second matcher it exits 0. So the case is the failing-first test of the behavior group, and it stays as the guard of the exclusion: a later edit that drops the second matcher fails it.

5. **No test reads the matcher, so no check code changes.** The issue asks to update "the check code that enforces the matcher", but `git grep -n 'ROADMAP_SERVICE_RECORDING_JOB_MATCHER'` prints nothing: `f1bacfff8` (#7234) removed `test_every_alert_rule_selects_only_series_the_stack_serves` with the constant, by the owner decision of 2026-11-25 that a test holds no value of a real manifest. A new test that asserted the literal would be such a test, and it could pass by an edit of the test alone. The promtool case asserts the behavior instead: the stage reading of 450 of 500 adds nothing to the ratio.

6. **The `roadmap-service-alerts` requirement gains a scenario and no sentence in its description.** The description is 478 characters, and `openspec validate roadmap-service-alerts --type spec --strict` exits 1 on a description above 500 characters, so a sentence of 100 characters there would break `openspec validate --all --strict` after the archive. The scenario names the matcher and the 0.5 result, so the live text still states the exclusion.

7. **The deltas carry the new spec text, and the archive writes it to `openspec/specs/`.** `openspec/config.yaml` has the pull request archive its own change as the last commit, and `openspec archive` replaces each MODIFIED requirement with the delta's block. A hand edit of `openspec/specs/` beside the delta would be overwritten or conflict, so the tasks edit no live spec by hand. The two documents, `k8s/README.md` and `docs/CLUSTER.md`, are hand-written and change in the pull request.

8. **The selector scenario of `product-monitoring-content` becomes the promtool case.** The old scenario (`openspec/specs/product-monitoring-content/spec.md:34`) said that a row work rule "whose matcher is not `job=~"roadmap-service|roadmap-.+"` fails the check", and no check does that since #7234. The requirement is modified anyway, so the scenario states what the promtool case proves and the false claim goes with it.

## Rejected alternatives

- **A negative lookahead, `job=~"roadmap-(?!stage$).+"`.** Prometheus reads a matcher with RE2, which has no lookahead. `promtool check rules` refuses it: `could not parse expression: 1:46: parse error: error parsing regexp: invalid or unsupported Perl syntax: `(?!`` (promtool 3.17.0, on a scratch rule file). The rule would not load.
- **List each row job in the regex, as `job=~"roadmap-service|roadmap-1|roadmap-2"`.** Each new row needs an edit of the rule, and the comment at `:20-24` says a move of the row work changes one name there and no consumer. The second matcher needs no edit for a row.
- **Change only the spent selector or only the limit selector.** In the case, a spent-side-only matcher gives 250 of 1000, which is 0.25, and a limit-side-only matcher gives 700 of 500, which is 1.4. Both are wrong, and both differ from the Service's 0.5.
- **Keep the stage Job in the ratio and rely on `RoadmapStageGitHubRequestsHigh`.** That is the defect: the reading of a stage pod is a second reading of the shared window, so it skews `RoadmapServiceGitHubRequestsHigh` by its timing, and the runbook row of `docs/CLUSTER.md:161` ends with a sentence that the requests of the stage Jobs do not count there. That sentence is false for both choices, because the shared window of the Service counts them, so task 2.1 replaces it.
- **Add a test that asserts the literal `job!="roadmap-stage"` in the rule file.** #7234 removed 162 test functions across 95 files by the owner decision of 2026-11-25, and a test that reads the literal passes when the rule and the test change together. The promtool case asserts the recorded value instead.
- **Hand edit `openspec/specs/product-monitoring-content/spec.md` and the other two specs.** The archive applies the delta to the same requirement, so the two edits collide; the delta is the single source of the new text.
- **Add a sentence to the description of "A high request volume warns".** The description is 478 characters, and a strict validation exits 1 above 500 (measured: 618 characters, exit 1). The scenario carries the exclusion instead.

## Risks / Trade-offs

- **[Risk] The Service ratio no longer shows the requests that a stage Job sends, so a stage Job that burns the shared GitHub budget could raise no Service alert.** → The Service ratio reads the Service pod, and that pod reports the same shared window that counts the requests of every Job of the installation, so those requests stay in it. `RoadmapStageGitHubRequestsHigh` (`k8s/devops/monitoring/prometheus-rules-values.yaml`) watches the requests of each stage Job against the same shared limit, and the runbook row of `docs/CLUSTER.md:162` reads it.
- **[Risk] A rename of the stage Job would leave the second matcher behind, because the case names `roadmap-stage` and would still pass with the old job's series.** → The name comes from the CronJob template `roadmap-stage` (`src/devops_cli/k8s/cluster_job.py:79`), and it is a literal in 22 lines of the rule file, 15 of `docs/CLUSTER.md` and 3 of `k8s/README.md`, so a rename is a searchable edit. The case keeps the name visible beside the ratio it guards.
- **[Risk] A series with no `job` label would satisfy `job!="roadmap-stage"`.** → The same selector requires `job=~"roadmap-service|roadmap-.+"`, and a series with no `job` label matches neither alternative, so it stays out as it does today.
- **[Risk] The ratio is a recorded series that a dashboard panel and a silence name.** → The record name does not change, so the panel and the silence keep working; only the value changes, and it changes to the Service budget alone, which is what the name and the runbook say.

## Migration Plan

The rule reaches the cluster through the values of the monitoring release: `devops k8s deploy-stack` gives `helm upgrade` the environment values and this file, and the chart writes the rule into the ConfigMap `prometheus-server`. No data migrates, and the recorded series keeps its name. A rollback is a revert of the commit and the same deploy. Until the deploy, the cluster keeps the old rule and the old ratio; the promtool case proves the new rule before the merge, with no request to the cluster.

## Open Questions

None. The issue's request to update the check code that enforces the matcher is answered by the evidence above: the check does not exist since #7234, so there is nothing to update, and this change adds no test that holds the literal.
