# The success of the roadmap jobs

Each roadmap job writes one result line for each attempt and gets a job grade from its lines. Each grade has one action, and each workflow follows the held-grade rule ([the held-grade rule](#the-held-grade-rule)) with `devops roadmap step grade-check` runs every 6 hours. The [agentic jobs guideline](../guidelines/agentic-jobs.md#measure-the-success-of-a-job) gives the method: why a log line and not a counter, the ratio `p`, the Wilson interval, the efficiency, and [the tuning loop](../guidelines/agentic-jobs.md#the-tuning-loop). This page gives the contract of devops-cli: the result line, the attempt and the intended result of each job, the queries and the grade table. The rules that a test checks are in the specs named at the end of this page.

The counters of the roadmap jobs give no common ratio. Each job counts other results, the review of refine counts no approval, and the alternatives check counts no refused reply. So each job writes a line, and Loki counts the lines.

## The result line

<!-- JOB_RESULTS_START -->

Each roadmap job writes one line for each attempt:

```text
roadmap job result: job=<job> repo=<owner/repo> item=#<n> result=<result> success=<true|false> class=<class> infra=<true|false> first_pass=<true|false> [effort=<high|low|medium|none>] <count>=<n> ... pipeline=1 unit=<unit|-> version=<version>
```

- **`job`**: `stage`, `implement`, `refine`, `refine_judge`, `alternatives`, `intake`, `fix_checks`, `fix_conflict`, `retitle`, `review`, `jev`, `code_review`, `grade_check`, `infra_apply`, `infra_plan`, `docs_audit`, `pages_health`, `brain_daily`.
- **`success`**: `true` when `result` is in `SUCCESS_RESULTS[job]` (Intended result below).
- **`class`**: failure class from `roadmap/failure.py`, or `none`.
- **`infra`**: `true` when `class` is in `INFRA_CLASSES` (`ci_infra`, `limit_reached`, `network`, `oom`, `provider`, `spend_limit`, `unschedulable`).
- **`first_pass`**: `true` when intended result and rule holds (`stage` (`plan_calls` <= `1`), `implement` (`repair_rounds` <= `0`), `refine` (`tries` <= `1`), `refine_judge` (`round` <= `1`, `findings` <= `0`), `alternatives` (`returns` <= `0`), `intake` (`fallbacks` <= `0`), `fix_checks` (`fix_checks_attempt` <= `1`), `fix_conflict` (`fix_conflict_attempt` <= `1`), `jev` (`retries` <= `0`), `code_review` (`chunk_retries` <= `0`, `fallbacks` <= `0`), `infra_apply` (`retries` <= `0`)).
- **`effort`**: `high|low|medium|none` on `implement`, `stage` lines (#6008), read from the `effort/*` label of the item at the attempt.
- **`pipeline`**: `PIPELINE_VERSION` (`1`), independent of release version.
- **Name charset**: values match `[A-Za-z0-9_.-]{1,64}` else `other`.

| Job | Where the line comes from | Results | Intended result | Counts and names |
| :--- | :--- | :--- | :--- | :--- |
| `stage` | Each item tried by a stage Job or round; check-in writer or recovered failed end. | `staged`, `needs_split`, `failed`, `degenerate`, `stopped` | `staged` | `attempt` (when checked out), `plan_calls`, `model_calls`, `tokens`, `seconds`, `plan` (pull number on `staged`), and `pull` with `row=watch` on a `stopped` line that the watch row writes for a plan draft (#11558). `model_calls` is the count of the model requests of the agent run, and an attempt with no such count leaves it out (#8205). A request that fails before any output is not counted, as the spend ledger does not count it. The check of a plan has its own log line (`The check of the plan ended`), and its model calls and its cost are not in this line (#12055). The agent run of the three-container Job is one plan call, whatever its count of model requests, so a staged attempt with no fix round is a first pass. An attempt that starts from a kept plan has no `plan_calls` (#5166). The line of an agent run that the spend ledger counted holds `cost_usd_micros`, `models`, `input_tokens_p50`, `input_tokens_max`, `model` and `route`, as the line of refine does; a run with no counted request has none of them (#9645). The line of a run whose `publish` phase ran holds what it got of the project brain (#9695): `brain_arm` (`digest` or `holdout`), `brain_exposed_count`, `brain_wrong_flags`, `brain_unsent` (proposals that the store did not take), `brain_dropped` (proposals files that were refused) and `brain_exposed`, the ids of the entries of its digest as one JSON list. |
| `implement` | Each runner Job reported by the implement row (or `watch` stop on stale drafts). | `drafted`, `yielded`, `stopped` | `drafted` | `attempt` (when checked out), `repair_rounds`, `tokens`, `seconds`, `pull` (`row=watch` on stop). A `stopped` line names `step` (the key of the step, such as `pull_request`) and `error` (the class name of the error), or `none` for a stop that the runner did not record (#9275). When the runner counted the cost of the run, the line also holds `cost_usd_micros`, next to `models`, `input_tokens_p50`, `input_tokens_max`, `model` and `route` (#9645). The line of a run whose `publish` phase ran holds what it got of the project brain (#9695): `brain_arm` (`digest` or `holdout`), `brain_exposed_count`, `brain_wrong_flags`, `brain_unsent` (proposals that the store did not take), `brain_dropped` (proposals files that were refused) and `brain_exposed`, the ids of the entries of its digest as one JSON list. |
| `refine` | Each item processed by a refine round (first key refusal logs `error` and stops). | Next step of the item or `error` | `agent`, `alternatives`, `blocked`, `cannot_build`, `date`, `edit`, `person`, `ready`, `split` | `attempt` (when checked out), `tries`; `failed_<n>` for failed form/gate checks on job failure; `branch_runs` (proposal runs of the item, #11390), and above 1 also `usable_runs` (proposals that passed the checks) and `late_runs` (runs that reached their time limit: the line lacks the tokens of their open model call) |
| `refine_judge` | Each model review of a bot-opened Ready proposal. | `approved`, `refused` | `approved` (each verdict that holds (before a `status/planned` or `status/new` reset)) | `round`, `findings`, `body_hash`; `finding` (the rule of the first open finding on `refused`, #9899) |
| `alternatives` | Each written check or failed alternatives check. | Verdict, `refused`, or `failed` | `covers`, `in-use`, `none`, `not-applicable`, `partly`, `rejected` | `attempt` (when checked out), `searches`, `returns`, `reason` |
| `intake` | Each candidate written by an intake round. | `placed`, `duplicate`, `skipped`, `failed` | `duplicate`, `placed` | `attempt` (when checked out), `fallbacks` |
| `fix_checks` | Each finished fix-checks Job reported by the watch row. | `repaired`, `rebased`, `ready`, `stopped`, `skipped`, `wait`, `failed`, `none`, `error`, `deadline` | `ready`, `rebased`, `repaired` | `attempt`, `fix_checks_attempt`, `seconds`, `end` (the reason of the condition of the Job, or its state). The class of a failure is the key `class` of the result line of the step: `provider` for an agent run that a model call error ended, `limit_reached` for an agent run that used its limit, `conflict` for a rebase that stopped on a conflict and else `ci_infra`, and `ci_infra` for `wait`. The watch row gives no class for a key `class` that names no value of `FailureClass`. A Job with no result line gets the class of its end: `timeout` for `deadline`, no class for `error`, and the class of its pod end for `none`, as for `implement` (#8188). |
| `fix_conflict` | Each finished fix-conflict Job reported by the watch row. | `resolved`, `no_conflict`, `refused`, `stopped`, `failed`, `none`, `error`, `deadline` | `no_conflict`, `resolved` | `attempt`, `fix_conflict_attempt`, `seconds`, `end` |
| `retitle` | Each item that `devops roadmap step retitle` checks (#5168, #5507). | `fault`, `clear`, `skipped` | `clear`, `fault`, `skipped` (all three outcomes of the rule sweep are successes) | none |
| `review` | Each `review` step call that records a verdict or fails a model call. | `judged`, `failed` | `judged` | `round`, `model_calls`; `kind`, `mode`, `verdict`, `source` |
| `jev` | Each Jev decision request from a decision point or `ask-jev`. | `decided`, `failed_open` | `decided` | `retries`; `point`, `answer` |
| `code_review` | Each non-dry-run `devops review` session on a PR, branch, or path. | `completed`, `partial`, `failed` | `completed` | `files`, `findings`, `chunk_retries`, `fallbacks` |
| `grade_check` | Each repository run of `devops roadmap step grade-check`; a run that skips for a pause with `--skip-if-paused` writes no line (#8979). | `checked`, `failed` | `checked` | none |
| `infra_apply` | Each apply run of `devops infra apply`, or the `publish` phase of its runner Job (#9286). | `applied`, `failed` | `applied` | `hosts`, `changed`, `retries`, `seconds`, `playbook` |
| `infra_plan` | Each run of `devops roadmap step infra-plan` that posts the plan comment, or the `publish` phase of its runner Job (#9286). | `planned`, `failed` | `planned` | `playbook` |
| `docs_audit` | Each repository run of `devops roadmap step docs-audit`, or the `publish` phase of its runner Job; a phase that an error stops writes `failed`, mode `off` writes no line (#8889), and a run that skips for a pause with `--skip-if-paused` writes no line (#8979). The grade reads the line of a scheduled run (container `main`) and of the `prepare` and `publish` phases, not the `failed` line of an `agent` phase (#9542). | `synced`, `planned`, `partial`, `failed` | `planned`, `synced` | `groups`, `filed`, `edited`, `closed` |
| `pages_health` | Each repository run of `devops roadmap step pages-health`; mode `off` writes no line (#8889), and a run that skips for a pause with `--skip-if-paused` writes no line (#8979). The grade reads the line from the container `main` (#9542). | `synced`, `planned`, `partial`, `failed` | `planned`, `synced` | `groups`, `filed`, `edited`, `closed` |
| `brain_daily` | Each repository run of `devops roadmap brain daily` (#9640); a run in mode `off` writes no line. | `applied`, `planned`, `failed` | `applied`, `planned` | `proposals_accepted`, `proposals_refused`, `entries_scored`, `cases_recorded` |

<!-- JOB_RESULTS_END -->

The Service logs the line as JSON on stdout, with the line in the field `message`. A command that a pod runs also logs the line as JSON on stderr, with the line in `message`: the command does its work inside `job_lines_to_stderr` (#5363, #5556, #8410). `devops roadmap sweep` does this for the rows that run in its process, such as `retitle`, and for the implement, fix-checks and fix-conflict Jobs that it reports (#11250). A command with no such block writes the line to no container log, and no grade counts it. The shared `cli` fixture of the tests fails a run with `--job-item`, `--phase` or `--skip-if-paused` when a line that it logs is not on its stderr one time. The OpenTelemetry logging handler sends `INFO` records of `roadmap/job_result.py` to the collector, so a local run and an agent session also export their result lines (#5169).

Every attempt logs `model_calls`, `tokens`, `seconds`, `cost_usd_micros` and `gh_requests` when recorded in its attempt context (#5168), plus `tool_calls`, `tool_errors`, `tool_error_top` and `tool_error_class` (#5179). A line holds no text of an issue, of a model or of a log. `src/devops_cli/roadmap/job_result.py` holds the form and the table above.

The agent phase of the three-container `stage` Job writes one log line for each tool call, and one line when an error stops the run, with the end, the type of the error and its HTTP status (#8205). A `stage` item that is staged with an open finding of the review is `failed` with the class `plan_defect`. An `implement` Job that recorded no result, such as a pod that the kernel killed, is `stopped`. A Job that failed with no result gets the class of its end from the status of its pod and its log, such as `oom` for a container that the kernel killed for its memory. It gets that class also when the report stops nothing, as for an item whose pull request merged during the run (#8176). Its `seconds` run from the start of its pod to its end, and are 0 when the Job is gone. The write that records a new Job on its item clears the tool counts and the repair rounds of an earlier Job (`implement.tools` and `implement.repair_rounds`). So the line of a Job holds only the repair rounds and the tool counts that its own runner recorded: a Job that recorded none holds `repair_rounds=0` and no `tool_calls`, `tool_errors`, `tool_error_top` or `tool_error_class` (#8176).

Some attempts write no line:

- A stop of the Service ends the round, and the attempt in progress writes no line. A stage Job runs outside the Service, so a stop of the Service ends no stage attempt (#4559).
- The actor that writes the check-in of a stage attempt writes its line, so each attempt counts once (#5556). A stage Job writes its line after its check-in, and only when the check-in found its check-out. A stage Job that a person starts has no check-out, so it writes its line, also at a `deadline` end. A stage Job that ends with no check-in, or whose check-in fails, writes no line. The row `stage` of the Service writes the line `failed` for it, with the class `timeout` for a `deadline` end, the class of the exit code or the log for a `failed` end, `limit_reached` for an eviction over the storage limit of the pod, and `ci_infra` for an eviction past the free count. A free eviction and a lost check-in of a Job that succeeded write no line. When the check-in of a Job finds no check-out of the Job, the Service ended the attempt, and the Job writes no line. When the API refuses the create of a stage Job, no Job exists to write a line, so the row `stage` writes the line `failed` itself, with the class `refused_tool` and the unit name of the Job that it would have made, and the attempt counts (#9575).
- An alternatives check writes no line when a person changed the text since the read. It writes none too when the store refuses its write because the body changed. The next round checks the item again.
- A refine item that a person or another job changed since the read writes no line. Refine writes at most its check-in with the result `changed`, the round does not fail, and the next round reads the item again. That check-in takes the attempt back, so the item keeps its count in `<job>.attempts` (#11968).
- An intake candidate that another writer changed between the plan and the write writes no line, for example an issue that `devops roadmap intake` in an agent session placed itself. Intake writes nothing for the candidate, the round does not fail, and the next plan decides the candidate again. The candidate still adds 1 to `devops_cli_roadmap_intake_candidates_total` with `result=skipped` (#5166).
- A scheduled run that `--skip-if-paused` stops during a maintenance pause writes no line: it prints the end time of `roadmap:pause` and exits 0 before it sends a GitHub request or calls a model, so the Workflow ends `Succeeded` and the attempt counts for no job (#8979).
- A `fix_checks` Job that ends with `skipped` and a reason that starts with `Head has moved` writes no line. The watch row still adds 1 to `devops_cli_service_fix_checks_jobs_total` with `result=skipped` (#6359).
- A `fix_checks` or `fix_conflict` Job that ends with `planned` writes no line. It is a dry run: in mode `plan` the Job runs its step with no `--confirm`, so the step judges the pull request, names the action that it would take and writes nothing. A dry run is no attempt of the job (#8176). Mode `plan` writes no unit record, so the row starts the Job of a due unit again when the cluster deleted the last one, and a line for each such Job would count one failed attempt each day. The watch row still writes the outcome `planned` on the Job, and adds 1 to `devops_cli_service_fix_checks_jobs_total` with `result=planned` for a fix-checks Job.

A change that adds a cap extension to a job adds the count `extensions` to the line of that job.

## The query

The dashboard `Roadmap Service Telemetry` (`k8s/devops/dashboards/roadmap-service-telemetry.json`) has the row `Roadmap Job Success`. It shows the 7-day ratio of each job against the line at 0.80, the attempts of each job with `too few` under 30, the share of the infrastructure cuts, the ratio of each day, and the failed checks (`failed_1` counts from `job=refine` failures with `infra=false` in panel `Refine: failed checks (7 d)`, #8197). Each panel holds its LogQL query. The label of the job is `roadmap_job`, because the stream already has the label `job`.

Each query reads the result lines with this base:

```logql
{namespace="devops", container=~"service|stage|prepare|judge|publish|main"} |= "roadmap job result:"
  | json message | drop __error__, __error_details__ | line_format "{{ or .message __line__ }}"
  |~ "^roadmap job result: "
  | regexp `^roadmap job result: job=(?P<roadmap_job>\S+) repo=\S+ item=\S+ result=(?P<result>\S+) success=(?P<success>\S+) class=(?P<failure_class>\S+) infra=(?P<infra>\S+)`
```

The selector reads the containers of the units that write the lines: the Service (`service`), a stage Job with one container (`stage`, #4559), the phases of a phased Job (`prepare`, `publish`, #6814), the review phase of the refine unit (`judge`, which writes the `refine_judge` line, #10265) and the pods of the Argo templates (`main`, #9542, #11250). The container `agent` of a phased Job, the container `runner` of a one-container runner pod and the other pods that run a coding agent stay out, because their logs hold the output of tests, which can hold copies of result lines. Of the runner Jobs, the docs-audit Job writes a result line from `prepare` and `publish`, the infra-apply Job writes its `infra_apply` line from `publish` (#8889, #9286), and the infra-plan Job writes its `infra_plan` line from `publish`, with `class=infra_plan` on a posted plan with status `failed` and a non-zero exit only when it cannot post the comment (#10489). A `prepare` or `agent` phase that an error stops writes a `failed` line too. The selector leaves out the `agent` container, so the grade does not count a failure of that phase. The sweep logs the line of an implement, fix-checks or fix-conflict runner Job when the Job ends. A stream that OpenTelemetry exports has no label `namespace`, so no line counts twice. `json` gives the message of a JSON line, which the Service and a Job pod both write. The fallback keeps an old plain line readable: it gets an error label, `drop` removes the label, because Loki refuses a metric query whose lines hold an error, and `line_format` then gives the full plain line. The filter `|~` keeps only a line that starts with the prefix: a line that the `regexp` does not match still counts, with no labels. `RESULT_LINES` of `roadmap/job_result.py` holds this base up to the `regexp`, and a test checks that each count of the dashboard starts with it. The plan funnel reads the `stage` and `implement` lines with the same selector (#11250).

Argo gives the name `main` to the container of a `container:` template. The scheduled steps `grade_check`, `docs_audit`, `pages_health` and `brain_daily` write one line there for each repository (#9542, #11250). The pods of `stage`, `refine`, `alternatives` and `intake` write their lines there, and the sweep writes there the lines of its rows (#11250). The selector reads the whole container `main`, so any other result line from it counts too. A `main` step runs no test, so no line there is a copy. The selector does not read the phase `agent`, so no grade counts the `failed` line that the phase `agent` writes when a docs-audit check tool fails, and a docs-audit Job that ends with `BackoffLimitExceeded` before its `publish` phase writes no counted line (#9542).

`devops roadmap eval grades` reads the same lines with LogQL metric instant queries, so no line limit applies. Its base also takes `repo` and `version` from the line, and each query groups by the job and the repository. For `refine` failures with `infra=false`, the report also counts every `failed_1` value with no cap and prints a second `Failed checks:` list beside `Failure classes:`, keeping `none` and all classes in the class list (#8197). Each query keeps only the labels that its aggregation and filters use with LogQL `keep` before its range or `unwrap` stage. If Loki rejects a count query with HTTP 400 at the series limit (`maximum number of series`), the command splits that query window in half down to a 1-hour floor and adds the counts together (#7064). `--dry-run` prints each query and sends no request. [Count the lines](../guidelines/agentic-jobs.md#count-the-lines) of the guideline gives the form of the ratio.

## The job grades

Each roadmap workflow gets a job grade from its result lines: `100`, `90`, `80`, `70`, `60`, `<60` or `too few`. Each grade has one action. A job grade is not the band of a decision point (ADR 0044). `devops roadmap eval grades` prints the grade of each workflow and repository, and `--format json` gives the same report to an agent. The report gives `p`, its interval and the efficiency of each job as [the guideline](../guidelines/agentic-jobs.md#the-grade) says. The `Score` column beside `Grade` shows the last Jev comparison score from `.data/roadmap/jev_eval_scores.jsonl` in the `jev` row (`none` when no score is stored).

`src/devops_cli/roadmap/job_grade.py` holds the grade table, and `devops docs generate` writes it here:

<!-- JOB_GRADES_START -->

| Grade | Rule | Name | Action | Efficiency work |
| :--- | :--- | :--- | :--- | :--- |
| `100` | every attempt is a first pass | Check the measure | Look for measure defects or bugs. Look for ways to tighten gates, restrictions and correction suggestions. | optimize |
| `90` | p ≥ 0.90 | Well performing | Apply routine updates and refinements. Give priority to new features. | optimize |
| `80` | 0.80 ≤ p < 0.90 | Acceptable | Find the leading failure modes. Give priority to fixes and fixer jobs that increase success. | optimize |
| `70` | 0.70 ≤ p < 0.80 | Degraded | Find the leading causes of failure, with high priority. | report only |
| `60` | 0.60 ≤ p < 0.70 | Ineffective | Look for implementation alternatives, or serious defects that a fix can correct. | report only |
| `<60` | p < 0.60 | Coin flip | Re-architect the workflow. | report only |
| `too few` | fewer than 30 attempts | Not graded | Show p and the interval. Give no grade. | report only |

- **Grade floor**: `30` non-infrastructure attempts minimum.
- **Trend windows**: `24h`, `6h`.
- **Signals**: `5` attempts or more with no success in `6h` triggers `broken`; infrastructure share above `20%` across `10` or more attempts in `24h` triggers `infra`.
- **Versions & classes**: shows versions with `10` or more attempts and the top `3` non-infrastructure failure classes.

<!-- JOB_GRADES_END -->

- **First pass & thresholds.** The generated `JOB_RESULTS` and `JOB_GRADES` blocks above hold the per-job `FIRST_PASS` rules, trend windows, signal thresholds, version minimums, and top-class limits directly from `job_result.py` and `job_grade_report.py`. Each result line records `first_pass=true` or `first_pass=false` from `FIRST_PASS` (treating a missing count as `0`, except `stage` requires `plan_calls`), and the grade report reads that `first_pass` field for jobs with a rule in `FIRST_PASS`.
- **Efficiency.** The report shows the efficiency only for a line with `tokens` and `seconds`. The efficiency work of each grade is in the last column of the table.
- **Per-model grades (`--by-model`).** Each result line records `model`, `route`, `models`, `input_tokens_p50`, and `input_tokens_max` (#5176), preserving `:` and `/` in model and route names. `devops roadmap eval grades --by-model` groups rows by workflow, model, and route, reports median and p90 of `input_tokens_max` alongside seconds and cost per success, and names `local candidate` (grade `90` or `100`, `n >= 30`, hosted route, `input_tokens_p90 <= 0.5 * context_window`) or `frontier candidate` (grade `< 80`, `n >= 30`, >= 50% capability failures). Candidates naming `claude-sonnet-5-5` show `frontier candidate, held by the owner` under the 2026-11-11 hold.
- **Per-effort grades (`--by effort`).** `devops roadmap eval grades --by effort` adds a count query grouped by `effort`, counts lines with no `effort=` field as `none`, prints a per-effort table with attempts, successes, `p`, and the Wilson 95% interval, and adds an `efforts` list to each workflow row in `--format json` without changing the workflow grade (#6008).
- **Proposal runs (`--by branch_runs`).** `devops roadmap eval grades --by branch_runs` groups the lines of the workflow `refine` by `branch_runs`, the number of proposal runs of the item. A line with no such count is a line of 1 run. The table gives the attempts, the successes, `p`, the Wilson 95% interval and the cost per success for each value, and `--format json` adds a `branch_runs` list to the row. The tokens of the review of a proposal are in the lines of `refine_judge`, for each value (#11390).
- **28-day history limits and efficiency targets (`#5174`).** The `roadmap-job-grades` Prometheus recording rules (`k8s/devops/monitoring/prometheus-rules-values.yaml`) compute the 28-day success ratio `p̄`, the binomial p-chart lower limit `p̄ − 3·√(p̄(1 − p̄)/n)` for the 7-day attempt count `n`, and the 28-day median, 28-day p90, and 7-day median of tokens, seconds, and cost per success. Once 28 days of lines and 100 attempts exist (`devops_cli:job_baseline_ready:bool == 1`), `devops roadmap eval grades` and `devops roadmap step grade-check` read these recorded series via `--prometheus-url` (or `prometheus.url`): a 7-day ratio below the lower limit adds the signal `under its own normal`, and a 7-day median over the 28-day p90 adds the signal `efficiency`, while owner floor grades stay unchanged. During cold start (`< 28` days or `< 100` attempts), no `under its own normal` signal is emitted, and a 7-day median 25% or more above the 28-day median adds the signal `efficiency`. The mean per success stays a number of the report and gives no signal, because a few large attempts raise it (#11401). With no Prometheus address or no recorded series, a run gives neither signal.
- **Release regression compare (`--since-version`).** `devops roadmap eval grades --since-version <V>` pages `/loki/api/v1/query_range` across all result lines, with the same `RESULT_LINE_SELECTOR` as the grade report (`src/devops_cli/roadmap/version_compare.py`, #5175), splits attempts into the 7 days before merge and up to 7 days from the first line of `V` (omitting the gap), runs `test_proportions_2indep` (`method="score"`) for success drops and `scipy.stats.mannwhitneyu` (on successful attempts plus failure-loaded per-success cost) for tokens and seconds, applies Benjamini-Hochberg control (`fdr_bh`), prints `too few` with no p-value below `MIN_ATTEMPTS`, and prints one aggregate grade across `V` and later versions. Shared links use `<!-- devops-signal {...} -->` (`src/devops_cli/roadmap/signal_link.py`), before/after effects live in `src/devops_cli/roadmap/effect.py`, and `k8s/devops/dashboards/roadmap-pipeline.json` marks `devops` syncs with its `Deploys` annotation query.

### The held-grade rule

A workflow holds a floor `F` (`90`, `80`, `70`, `60`, or `100` for every attempt being a first pass) when its 7-day ratio `p >= F` with 30 or more attempts at 3 daily checks in a row, and keeps `F` until the Wilson 95% upper bound falls strictly below `F`. The held grade is the highest floor that the workflow holds.

`devops roadmap step grade-check` tracks held-grade transitions across 14 daily 7-day snapshots (#5173), 1 day apart (a run every 6 hours counts each day once), and reads recorded limits and efficiency signals from Prometheus (#5174) instead of running 4-week Loki baseline queries. One range query gives the records at the same 14 daily checks (#11520). The JSON line of a run gives in `baselines` the number of workflows with a recorded baseline. A run that reads none logs one line that names the cause: no `prometheus.url`, or no series (#11401).

### The grade issue of a workflow

When `roadmap.grade_check.mode` is `on`, the step keeps at most one open issue for each workflow and repository. It files an issue for a drop to a lower grade, for grade `100` (a check of the measure), and for the signal `efficiency` at grade `80` or `90`. The body follows the held grade and the top failure classes. Its marker keeps the trigger that filed the issue: `drop`, `grade_100`, or the resource `tokens`, `seconds` or `cost` of an `efficiency` issue (#11520). A marker with no trigger reads as `grade_100` at grade `100` and as `drop` at each other grade. The issue ends as follows (#11399):

- **Grade `100`.** The agent or person that checks the measure closes the issue. The closed issue stops a new one while the workflow holds grade `100`. The workflow leaves grade `100` when a later daily check misses a first pass or holds another grade. When it then holds grade `100` again, the step files a new issue.
- **A drop.** The step closes the issue after 7 daily checks in a row at grade `80` or better with no `efficiency` signal.
- **`efficiency`.** The step closes the issue after the same 7 checks, when the records show that the 7-day median of its resource is not over the limit. A run with no baseline changes no `efficiency` issue. A closed issue stops a new one for its resource while the median stays over the limit at each daily check. When a check finds the median under the limit, from the last check before the close on, the next rise files a new issue (#11520).
- **`too few`.** The step closes the issue of each grade with one comment that names the held grade `too few`.

## The forge outcome of implement

The implement Job ends at its draft (#6559), so its line `drafted` says only that the Job handed the draft to the watch row and the fix-checks Jobs. The line names the draft in the field `pull`. `devops roadmap eval grades` groups the `drafted` lines by the repository, the item and `pull`, and scores each group once by that pull request, which the search of the bot pull requests finds by its number:

- a pull request that merged, or that is open and out of draft, is a success: with n lines in the group, 1 success and n - 1 failures, because an earlier Job of the same pull request did not reach the outcome alone;
- a pull request that closed with no merge is a failure: n failures;
- a pull request that is still a draft has no outcome yet: its n lines stay out of the attempts, and the row counts them in `drafts_pending`.

Each `stopped` line of the watch row for a pull request (the name `row` with the value `watch`, #8183) is the outcome of one hand-off. The report takes one `drafted` line of that pull request out of the attempts for each such line, so one delivery counts one time. The group scores the lines that stay.

A line with no `pull`, from a Job before the field, takes the outcome of the newest delivery of its item. The window grade, its first passes and its efficiency per success take this score. The versions, the trend windows and the dashboard count the lines as written, where `drafted` is a success. With no `service.github_app.slug` the report reads no pull request, so a `drafted` line counts as the line says. A Job of the runner image before #6559 wrote `ready`, so a Job that ends during the rollout counts as `stopped`.

### The stop of a plan draft

The watch row logs a plan-draft stop as `job=stage result=stopped` with `row=watch` and the plan pull request in `pull` (#11558). The plan has no implement Job, so the stop writes no result line of `implement`. A delivery draft keeps its `implement` stop line, also when the delivery uses the plan branch named by `implement.pr`.

For each such `stage` stop, `devops roadmap eval grades` takes one `staged` line of the same repository, item and `plan` out of the window attempts, successes and first passes. The stop line counts as written. One plan then counts one stopped attempt of `stage`. The versions, the trend windows and the dashboard count the lines as written.

## The verdicts of the bot pull requests

The result line of `stage` and `implement` tells only how the attempt ended. The pull request review gate gives each plan and delivery pull request of the bot one verdict, which tells whether its work can be used (owner, 2026-11-16, #5968). A workflow label records the verdict (`src/devops_cli/roadmap/workflow_labels.py`), and `devops gh label sync` creates the labels. A person or an agent vet sets the label by hand.

| Verdict | Meaning | Label on a plan | Label on a delivery | Score |
| :--- | :--- | :--- | :--- | :--- |
| Mergeable | The pull request can merge as it is. | `verdict/mergeable` | `verdict/mergeable` | 1 (success) |
| Needs fix | The work is usable after a fix of the pull request. | `verdict/fix-implementation` | `verdict/fix-implementation` | `roadmap.verdict_partial_score`, default 0.5 (partial success) |
| Discard plan, plan again | The plan cannot be built; the stage job plans the item again. | `verdict/discard-plan` | none | 0 (failure of stage) |
| Discard implementation, implement again | The code cannot be fixed; the implement job builds the plan again. | none | `verdict/discard-implementation` | 0 (failure of implement) |
| Issue changed | The issue was updated or related work merged, so the work must change to match. | `verdict/issue-changed` | `verdict/issue-changed` | not scored |

- **One label for each verdict and kind.** `verdict/fix-implementation` is the verdict needs fix of a plan and of a delivery (#8039). `verdict/discard-plan` belongs to a plan, and `verdict/discard-implementation` to a delivery. A first verdict label of the other kind, such as `verdict/discard-plan` on a delivery, leaves the pull request unscored, and the read logs why.
- **The kind and the job.** A pull request of the bot whose title starts with `docs(spec): plan #` (or legacy `docs(openspec): plan #`) is a plan and scores `stage`. Each other pull request of the bot is a delivery and scores `implement`.
- **The first verdict.** The first label event of a verdict label gives the verdict of a pull request. A later verdict, such as `verdict/mergeable` after a fix, keeps the history and does not change the score. A pull request with no verdict is open, and stays out of the score.
- **The read.** `devops roadmap eval grades` reads the pull requests of the bot of `service.github_app.slug` that changed in the window (`updated:>=`), with one GraphQL search for each 100 pull requests. The same request gives the label events, the head branch, the state, the draft flag and the creation time. The verdicts count only the pull requests that the bot opened in the window; a delivery opened before the window gives only its forge outcome. `--repo` puts the repository in the search, and `--dry-run` prints the search. With no slug, the report reads no verdict and names the setting.
- **The report.** For each stage and implement row, the report gives the attempt ratio `p`, the pull requests, the open and the unscored ones, the count of each verdict with its share of the pull requests with a verdict, and the verdict score:

  ```text
  score = (mergeable + w × needs fix) / (mergeable + needs fix + failures of the job)
  ```

  `w` is `roadmap.verdict_partial_score`. The score is none when no pull request has a scored verdict. `--format json` gives the same values in the field `verdicts` of each row.

### Evaluating a model change for `review`

`devops roadmap eval review` compares the verdict of the first reviewer (the `review` model) against `human-verdict/mergeable` and `human-verdict/reject` labels on closed pull requests (skipping `human-verdict/issue-changed` and unlabeled pull requests) and prints `agreement=<ratio> count=<n>`. A model change of `review` uses this agreement together with the `p90` `input_tokens_max` from `devops roadmap eval grades --by-model`; `judged` alone does not suffice.

## The stage plan outcome

Opening a plan pull request is only the proxy for `stage`. `devops roadmap eval grades` also scores each open plan pull request by whether its plan builds (`plan_outcome`, #5603):

- **How it links plans to deliveries.** Each `plan` pull request joins to the latest `implement` result line whose `plan` field equals the plan pull request number. `stage_plan_query` reads the `plan=<n>` field from `stage` `staged` result lines when linking staged attempts.
- **Outcome rules (first match wins).**
  1. First verdict `verdict/fix-implementation` or `verdict/discard-plan` on the plan -> failed (`verdict`).
  2. Closed plan pull request that did not merge -> failed (`closed_plan`).
  3. Joined `implement` attempt `drafted` with delivery `forge_outcome` merged, or a merged delivery for the same issue without `verdict/discard-plan` -> built.
  4. Joined `implement` attempt `stopped` with `failure_class` in (`outside_plan`, `plan_defect`, `tests_lost`) -> failed (`stopped_outside_plan`, `stopped_plan_defect`, `stopped_tests_lost`).
  5. Otherwise -> open (stays out of the scored denominator).
- **Funnel and tokens.** The `stage` row reports `Plans that build <built>/<decided>` (`plan_outcome` in `--format json` with `plans_opened`, `plans_built`, `plans_failed`, `plans_open`, `build_rate`, `failure_reasons`, and `failed_implement_tokens`), summing `tokens` from `implement` attempts that stopped on a failed plan.

## Specs

- `openspec/specs/roadmap-service-logs/spec.md`, requirement "Each roadmap job logs one result line for each attempt".
- `openspec/specs/roadmap-job-grades/spec.md`, the job grade of each workflow and the report of `devops roadmap eval grades`.

## The item cohort funnel

`devops roadmap eval funnel --since <date> [--repo <owner/name>] [--loki-url <url>] [--json]` follows each roadmap item cohort by the ISO week (`YYYY-Www`) of its latest active `status/ready` label event (`unlabeled` `status/ready` cancels an earlier event when the item leaves `Ready` without moving forward to `status/planned`, `status/in-progress`, `status/in-review`, or `status/blocked`). Each item takes path `continue` when its delivery pull request shares the head branch of its plan pull request, and path `G1` when the branches differ or a merged plan pull request precedes delivery.

For each cohort step (`New (placed) to Ready`, `Ready to plan PR open`, `plan PR merged to ready delivery PR` or `plan PR open to ready delivery PR`, and `ready delivery PR to merge`), the report prints `n`, pass share, Wilson 95% bounds, smallest detectable change (half-width of the Wilson interval), median and `p90` pass duration, `in progress` count for open items younger than that step's window `p90` pass duration (excluded from `n`), and cohort `tokens` and `cost_usd_micros` per success alongside per-item New-to-staged tokens and missing result-line counts.

The command reads the items of the window with paced GitHub GraphQL searches. One search holds 100 issues with their `labeled`, `unlabeled` and `cross-referenced` timeline events, and with the pull request of each reference and its ready-for-review and convert-to-draft events. The number of requests therefore does not grow by one for each issue. GitHub returns 1,000 results of each search at most, so a larger window is read in date slices of the `updated:` qualifier. The report does not change for the same data. A reference from a pull request of another repository gives the item no pull request.

With `--dry-run`, the command prints the paced GitHub GraphQL searches and Loki metric instant queries (`RESULT_LINES`) and sends no requests.
