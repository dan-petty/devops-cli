# The success of the roadmap jobs

Each roadmap job writes one result line for each attempt and gets a job grade from its lines. Each grade has one action, and each workflow follows the held-grade rule ([the held-grade rule](#the-held-grade-rule)) with daily `devops roadmap step grade-check` runs. The [agentic jobs guideline](../guidelines/agentic-jobs.md#measure-the-success-of-a-job) gives the method: why a log line and not a counter, the ratio `p`, the Wilson interval, the efficiency, and [the tuning loop](../guidelines/agentic-jobs.md#the-tuning-loop). This page gives the contract of devops-cli: the result line, the attempt and the intended result of each job, the queries and the grade table. The rules that a test checks are in the specs named at the end of this page.

The counters of the roadmap jobs give no common ratio. Each job counts other results, the review of refine counts no approval, and the alternatives check counts no refused reply. So each job writes a line, and Loki counts the lines.

## The result line

Each roadmap job writes one line for each attempt:

```text
roadmap job result: job=<job> repo=<owner/repo> item=#<n> result=<result> success=<true|false> class=<class> infra=<true|false> first_pass=<true|false> [effort=<low|medium|high|none>] <count>=<n> ... pipeline=<n> unit=<unit|-> version=<version>
```

- `job` is `stage`, `implement`, `refine`, `refine_judge`, `alternatives`, `intake`, `fix_checks`, `fix_conflict`, `retitle`, `review`, `jev`, `code_review`, or `grade_check`.
- `success` is `true` when the result is the intended result of the job (table below).
- `class` is the failure class of `roadmap/failure.py`, or `none`.
- `infra` is `true` for a class that a cut of the infrastructure gives: `provider`, `ci_infra`, `oom`, `limit_reached` and `spend_limit`. The ratio of the dashboard counts these attempts as failures and shows their share apart. The job grade leaves them out of `p`.
- `first_pass` is `true` when the attempt succeeded with no fix round (table below, #5168).
- `effort` is `low`, `medium`, `high`, or `none` on `stage` and `implement` lines (#6008), read from the `effort/*` label of the item at the attempt.
- `pipeline` holds `PIPELINE_VERSION` (`src/devops_cli/roadmap/job_result.py`), bumped when a job or predicate changes, independent of the package release version (#5500).
- `unit` holds the unit name when a pod ran the attempt, or `-` when omitted (#5500).
- The counts and the names of the job follow, and the devops-cli version ends the line, so a query can compare two images. Every attempt logs `model_calls`, `tokens`, `seconds`, `cost_usd_micros` and `gh_requests` when recorded in its attempt context (#5168), plus `tool_calls`, `tool_errors`, `tool_error_top` and `tool_error_class` (#5179).

The Service logs the line as JSON on stdout, with the line in the field `message`. A Job pod also logs the line as JSON on stderr, with the line in `message`: `job_lines_to_stderr` wraps `devops roadmap stage --job-item` and writes it there (#5363, #5556, #8410). The OpenTelemetry logging handler sends `INFO` records of `roadmap/job_result.py` to the collector, so a local run and an agent session also export their result lines (#5169).

A line holds no text of an issue, of a model or of a log. Each value is a number or a fixed name. The writer changes a value with another character than a letter, a digit, `_`, `-` or `.` to `other`. `src/devops_cli/roadmap/job_result.py` holds the form and the table below.

## The attempt and the intended result of each job

| Job | Where the line comes from | Results | Intended result | Counts and names |
| :--- | :--- | :--- | :--- | :--- |
| `stage` | Each item that a stage Job or a round tried. A stage Job writes the line after its check-in, and the Service writes the line of each failed end that it recovers. A left-out item writes no line. | `staged`, `needs_split`, `failed`, `degenerate` | `staged`: the plan pull request is open. The grade also tracks which opened plan builds (see [The stage plan outcome](#the-stage-plan-outcome)). | `plan_calls`, `tokens`, `seconds`, `plan` (the pull request number on `staged`). `plan_calls` counts the plan calls that the attempt made to the model, also with a client that keeps no trace. The agent run of the three-container Job is one plan call, whatever its count of model requests, so a staged attempt with no fix round is a first pass (#8205). An attempt that starts from a kept plan has no `plan_calls` (#5166). |
| `implement` | Each runner Job that ended, when the `implement` row reports it. A Job whose own selection left its item out writes no line, for the first 3 such Jobs of the item in a row (#8001). | `drafted`, `yielded`, `stopped` | `drafted`: the draft pull request holds the final title and body (#6559). The line is the record of the hand-off: the grade scores it by the forge outcome of the delivery (see [The forge outcome of implement](#the-forge-outcome-of-implement)). | `repair_rounds`, `extensions`, `tokens`, `seconds`, `pull` (the draft). The watch row also writes one `stopped` line with the name `row` set to `watch` and the field `pull` when it stops the item of a draft that no actor takes (#8183). |
| `refine` | Each item that a round refined. A key that the gateway refuses ends the round at its first model call, and the round writes the `error` line of that item with the class `provider` or `spend_limit`, writes nothing to the item, and raises the error (#8184). | The next step of the item, or `error` for a failed model call or write | Each next step that is a wait: `ready`, `person`, `split`, `blocked`, `alternatives` (a ready proposal waits on the verdict of the alternatives check, #2951) or `edit` (only a body edit lets refine write a design). `retry` and `failed` are failures of the job (#6037). | `tries`. A job failure adds the names `failed_<n>`, one for each failed check: each failed part of a form check first, such as `failed_1=acceptance_criteria.0.then`, with the class `form_check`, then the name of each other check: `dependencies`, `investigation_stopped`, `missing_source`, `unanswered_question` or `judge_refused`. These checks have no class of `roadmap/failure.py`, so a line with none but them holds `class=none`, and a query counts the failures by `failed_1` (#8176). |
| `refine_judge` | Each review of the proposal for an item that a bot opened that calls the model. A kept approval writes no line. | `approved`, `refused` | Each verdict that holds (`approved` before a `status/planned` label event; `refused` before a `status/new` label event or a later approval with another `body_hash`). Open verdicts leave the ratio (#5905). | `round`, `findings`, `body_hash` |
| `alternatives` | Each check that the round wrote, and each failed check. | The verdict, `refused` or `failed` | Each verdict | `searches` (the searches that a provider answered) and `returns` (the replies sent back to the model), also for `refused` and `failed`, `reason` (the skip class, or the code of the error) |
| `intake` | Each candidate that a round wrote. | `placed`, `duplicate`, `skipped`, `failed` | `placed` and `duplicate` | `fallbacks` |
| `fix_checks` | Each fix-checks Job that the watch row started and that ended, when the row reports it (#5027). A Job that left no result line, such as a pod that an eviction ended with exit 75, writes `none`, and the unit gets the next attempt within `roadmap.implement.continuations_per_item`. A Job that its deadline ended writes `deadline`, and a command that exited 1 writes `error`; neither gets a next attempt (#6018). | The result of the step `fix-checks`: `repaired`, `rebased`, `ready`, `stopped`, `skipped`, `wait` or `failed`, or `none`, `error` or `deadline` | `repaired`, `rebased` and `ready`: the Job pushed a repair of the check, pushed the branch rebased onto main with no fix (#6639), or marked its repaired draft ready. | `attempt`, `seconds`, `end` (the reason of the condition of the Job, or its state). The class of a failure is the key `class` of the result line of the step: `provider` for an agent run that a model error ended, `ci_infra` for `wait`. A Job with no result line gets the class of its end: `timeout` for `deadline`, else the class of its pod, as for `implement` (#8188). |
| `fix_conflict` | Each fix-conflict Job that the watch row started and that ended, when the row reports it (#5028). A Job that left no result line writes `none`, `error` or `deadline`, by the rules of a fix-checks Job. | The result of the step `fix-conflict`: `resolved`, `no_conflict`, `refused`, `stopped` or `failed`, or `none`, `error` or `deadline` | `resolved` and `no_conflict`: the Job pushed the branch rebased onto the default branch with each conflict settled, or found no merge conflict on the judged head. `refused`, `stopped` and `failed` leave the conflict: a bound of the step refused the pull request, a cap, a release path or a conflict that tier 1 does not settle stopped the round, or a git command failed. | `attempt`, `seconds`, `end` (the reason of the condition of the Job, or its state) |
| `retitle` | Each item that `devops roadmap step retitle` checks (#5168, #5507). | `fault`, `clear`, `skipped` | `fault`, `clear`, `skipped`: all three outcomes of the rule sweep are successes; unexpected errors emit the error counter. | none |
| `review` | Each call of the step `review` that gives a bot pull request a verdict, or whose model call fails, in the mode `plan` too (#5969). A call that a guard skips or stops, that waits for its checks, or that the cap of verdicts stops writes no line. | `judged`, `failed` | `judged`: the pull request has one verdict. The verdict itself scores the stage or the implement job in `devops roadmap eval grades` (#5968). | `round`, `model_calls`; the names `kind`, `mode`, `verdict` and `source` (`rule` or `model`). A failure has the class `provider` or `limit_reached`. |
| `code_review` | Each session of `devops review` on a pull request, a branch or a path that reviews at least one file or one routed file, and writes no line for `--summary` or a dry run (#5170). `item` is the pull request number, or `none`; `repo` is the repository of the target. | `completed`, `partial`, `failed` | `completed`: each file of the target was reviewed and the report was written. `partial`: a file failed and the report was still written. `failed`: the session raised before it wrote a report. The class is the failure class of the first failed file or of the error. | `files`, `findings`, the counts of the attempt; `chunk_retries` and `fallbacks` only when the session retries or falls back. The precision of the findings stays in `devops review stats`. |
| `jev` | Each Jev model request from a decision point or `ask-jev` (#5171). | `decided`, `failed_open` | `decided`: Jev returned a valid answer. | `retries`; the names `point` and `answer` (band or option label, never free text). |
| `grade_check` | Each run of `devops roadmap step grade-check` for a repository (#5173). | `checked`, `failed` | `checked`: the step evaluated the workflow held grades of the repository and planned or reconciled issues. | none |

The agent phase of the three-container `stage` Job writes one log line for each tool call, and one line when an error stops the run, with the end, the type of the error and its HTTP status (#8205). A `stage` item that is staged with an open finding of the review is `failed` with the class `plan_defect`. An `implement` Job that recorded no result, such as a pod that the kernel killed, is `stopped`. A Job that failed with no result gets the class of its end from the status of its pod and its log, such as `oom` for a container that the kernel killed for its memory. It gets that class also when the report stops nothing, as for an item whose pull request merged during the run (#8176). Its `seconds` run from the start of its pod to its end, and are 0 when the Job is gone. The write that records a new Job on its item clears the tool counts and the repair rounds of an earlier Job (`implement.tools` and `implement.repair_rounds`). So the line of a Job holds only the repair rounds and the tool counts that its own runner recorded: a Job that recorded none holds `repair_rounds=0` and no `tool_calls`, `tool_errors`, `tool_error_top` or `tool_error_class` (#8176).

Some attempts write no line:

- A stop of the Service ends the round, and the attempt in progress writes no line. A stage Job runs outside the Service, so a stop of the Service ends no stage attempt (#4559).
- The actor that writes the check-in of a stage attempt writes its line, so each attempt counts once (#5556). A stage Job writes its line after its check-in, and only when the check-in found its check-out. A stage Job that a person starts has no check-out, so it writes its line, also at a `deadline` end. A stage Job that ends with no check-in, or whose check-in fails, writes no line. The row `stage` of the Service writes the line `failed` for it, with the class `timeout` for a `deadline` end, the class of the exit code or the log for a `failed` end, and `ci_infra` for an eviction past the free count. A free eviction and a lost check-in of a Job that succeeded write no line. When the check-in of a Job finds no check-out of the Job, the Service ended the attempt, and the Job writes no line.
- An alternatives check whose body a person changed since the read writes no line. The next round checks the item again.
- A refine item that a person or another job changed since the read writes no line. Refine does not write the item, the round does not fail, and the next round reads the item again.
- An intake candidate that another writer changed between the plan and the write writes no line, for example an issue that `devops roadmap intake` in an agent session placed itself. Intake writes nothing for the candidate, the round does not fail, and the next plan decides the candidate again. The candidate still adds 1 to `devops_cli_roadmap_intake_candidates_total` with `result=skipped` (#5166).
- A `fix_checks` Job that ends with `skipped` and a reason that starts with `Head has moved` writes no line. The watch row still adds 1 to `devops_cli_service_fix_checks_jobs_total` with `result=skipped` (#6359).
- A `fix_checks` or `fix_conflict` Job that ends with `planned` writes no line. It is a dry run: in mode `plan` the Job runs its step with no `--confirm`, so the step judges the pull request, names the action that it would take and writes nothing. A dry run is no attempt of the job (#8176). Mode `plan` writes no unit record, so the row starts the Job of a due unit again when the cluster deleted the last one, and a line for each such Job would count one failed attempt each day. The watch row still writes the outcome `planned` on the Job, and adds 1 to `devops_cli_service_fix_checks_jobs_total` with `result=planned` for a fix-checks Job.

A change that adds a cap extension to a job adds the count `extensions` to the line of that job.

## The query

The dashboard `Roadmap Service Telemetry` (`k8s/devops/dashboards/roadmap-service-telemetry.json`) has the row `Roadmap Job Success`. It shows the 7-day ratio of each job against the line at 0.80, the attempts of each job with `too few` under 30, the share of the infrastructure cuts, the ratio at each daily check, and the failed checks (`failed_1` counts from `job=refine` failures with `infra=false` in panel `Refine: failed checks (7 d)`, #8197). Each panel holds its LogQL query. The label of the job is `roadmap_job`, because the stream already has the label `job`.

Each query reads the result lines with this base:

```logql
{namespace="devops", container=~"service|stage|prepare|publish"} |= "roadmap job result:"
  | json message | drop __error__, __error_details__ | line_format "{{ or .message __line__ }}"
  |~ "^roadmap job result: "
  | regexp `^roadmap job result: job=(?P<roadmap_job>\S+) repo=\S+ item=\S+ result=(?P<result>\S+) success=(?P<success>\S+) class=(?P<failure_class>\S+) infra=(?P<infra>\S+)`
```

The selector reads the containers of the units that write the lines: the Service (`service`), the pod of each stage Job (`stage`, #4559). A runner pod and the other pods that run a coding agent stay out, because their logs hold the output of tests, which can hold copies of result lines. A stream that OpenTelemetry exports has no label `namespace`, so no line counts twice. `json` gives the message of a JSON line, which the Service and a Job pod both write. The fallback keeps an old plain line readable: it gets an error label, `drop` removes the label, because Loki refuses a metric query whose lines hold an error, and `line_format` then gives the full plain line. The filter `|~` keeps only a line that starts with the prefix: a line that the `regexp` does not match still counts, with no labels. `RESULT_LINES` of `roadmap/job_grade_report.py` holds this base up to the `regexp`, and a test checks that each count of the dashboard starts with it.

`devops roadmap eval grades` reads the same lines with LogQL metric instant queries, so no line limit applies. Its base also takes `repo` and `version` from the line, and each query groups by the job and the repository. For `refine` failures with `infra=false`, the report also counts every `failed_1` value with no cap and prints a second `Failed checks:` list beside `Failure classes:`, keeping `none` and all classes in the class list (#8197). Each query keeps only the labels that its aggregation and filters use with LogQL `keep` before its range or `unwrap` stage. If Loki rejects a count query with HTTP 400 at the series limit (`maximum number of series`), the command splits that query window in half down to a 1-hour floor and adds the counts together (#7064). `--dry-run` prints each query and sends no request. [Count the lines](../guidelines/agentic-jobs.md#count-the-lines) of the guideline gives the form of the ratio.

## The job grades

Each roadmap workflow gets a job grade from its result lines: `100`, `90`, `80`, `70`, `60`, `<60` or `too few`. Each grade has one action. A job grade is not the band of a decision point (ADR 0020). `devops roadmap eval grades` prints the grade of each workflow and repository, and `--format json` gives the same report to an agent. The report gives `p`, its interval and the efficiency of each job as [the guideline](../guidelines/agentic-jobs.md#the-grade) says.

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

<!-- JOB_GRADES_END -->

- **First pass.** A first pass is a success with no fix round. The grade `100` needs a first pass for each attempt. Every job line holds the counts of its rule (`FIRST_PASS` in `src/devops_cli/roadmap/job_result.py`): `stage` (`plan_calls` ≤ 1), `implement` (`repair_rounds` = 0, `extensions` = 0), `refine` (`tries` = 1), `refine_judge` (`round` = 1, `findings` = 0), `alternatives` (`returns` = 0), `intake` (`fallbacks` = 0), `fix_checks` (`attempt` = 1, #5027), `fix_conflict` (`attempt` = 1, #5028), `jev` (`retries` = 0, #5171), and `code_review` (`chunk_retries` = 0, `fallbacks` = 0, #5170: the session retries no chunk and falls back to no model today, so both counts are 0 or absent). A line with no count of the rule is no first pass, such as a `stage` line with no `plan_calls`.
- **Windows.** The 7-day window gives the grade. The report also shows the attempts and the successes of the last 24 hours and of the last 6 hours. 5 attempts or more with no success in 6 hours give the signal `broken`. An infrastructure share over 20% of 10 attempts or more in 24 hours gives the signal `infra`, and not a grade.
- **Versions.** The report shows each devops-cli version that has 10 attempts or more in the window.
- **Failure classes.** The report shows the 3 largest failure classes of the attempts with `infra=false`.
- **Efficiency.** The report shows the efficiency only for a line with `tokens` and `seconds`. The efficiency work of each grade is in the last column of the table.
- **Per-model grades (`--by-model`).** Each result line records `model`, `route`, `models`, `input_tokens_p50`, and `input_tokens_max` (#5176), preserving `:` and `/` in model and route names. `devops roadmap eval grades --by-model` groups rows by workflow, model, and route, reports median and p90 of `input_tokens_max` alongside seconds and cost per success, and names `local candidate` (grade `90` or `100`, `n >= 30`, hosted route, `input_tokens_p90 <= 0.5 * context_window`) or `frontier candidate` (grade `< 80`, `n >= 30`, >= 50% capability failures). Candidates naming `claude-sonnet-5-5` show `frontier candidate, held by the owner` under the 2026-11-11 hold.
- **Per-effort grades (`--by effort`).** `devops roadmap eval grades --by effort` adds a count query grouped by `effort`, counts lines with no `effort=` field as `none`, prints a per-effort table with attempts, successes, `p`, and the Wilson 95% interval, and adds an `efforts` list to each workflow row in `--format json` without changing the workflow grade (#6008).
- **28-day history limits and efficiency targets (`#5174`).** The `roadmap-job-grades` Prometheus recording rules (`k8s/devops/monitoring/prometheus-rules-values.yaml`) compute the 28-day success ratio `p̄`, the binomial p-chart lower limit `p̄ − 3·√(p̄(1 − p̄)/n)` for the 7-day attempt count `n`, and the 28-day median, 28-day p90, and 7-day median of tokens, seconds, and cost per success. Once 28 days of lines and 100 attempts exist (`devops_cli:job_baseline_ready:bool == 1`), `devops roadmap eval grades` and `devops roadmap step grade-check` read these recorded series via `--prometheus-url` (or `prometheus.url`): a 7-day ratio below the lower limit adds the signal `under its own normal`, and a 7-day median over the 28-day p90 adds the signal `efficiency`, while owner floor grades stay unchanged. During cold start (`< 28` days or `< 100` attempts) or without a Prometheus address, no `under its own normal` signal is emitted and the fixed `+25%` efficiency rule applies.
- **Release regression compare (`--since-version`).** `devops roadmap eval grades --since-version <V>` pages `/loki/api/v1/query_range` across all result lines (`src/devops_cli/roadmap/version_compare.py`, #5175), splits attempts into the 7 days before merge and up to 7 days from the first line of `V` (omitting the gap), runs `test_proportions_2indep` (`method="score"`) for success drops and `scipy.stats.mannwhitneyu` (on successful attempts plus failure-loaded per-success cost) for tokens and seconds, applies Benjamini-Hochberg control (`fdr_bh`), prints `too few` with no p-value below `MIN_ATTEMPTS`, and prints one aggregate grade across `V` and later versions. Shared links use `<!-- devops-signal {...} -->` (`src/devops_cli/roadmap/signal_link.py`), before/after effects live in `src/devops_cli/roadmap/effect.py`, and `k8s/devops/dashboards/roadmap-pipeline.json` marks `devops` syncs with its `Deploys` annotation query.

### The held-grade rule

A workflow holds a floor `F` (`90`, `80`, `70`, `60`, or `100` for every attempt being a first pass) when its 7-day ratio `p >= F` with 30 or more attempts at 3 daily checks in a row, and keeps `F` until the Wilson 95% upper bound falls strictly below `F`. The held grade is the highest floor that the workflow holds.

`devops roadmap step grade-check` tracks held-grade transitions across 14 daily 7-day checks (#5173) and reads recorded limits and efficiency signals from Prometheus (#5174) instead of running 4-week Loki baseline queries.

## The forge outcome of implement

The implement Job ends at its draft (#6559), so its line `drafted` says only that the Job handed the draft to the watch row and the fix-checks Jobs. The line names the draft in the field `pull`. `devops roadmap eval grades` groups the `drafted` lines by the repository, the item and `pull`, and scores each group once by that pull request, which the search of the bot pull requests finds by its number:

- a pull request that merged, or that is open and out of draft, is a success: with n lines in the group, 1 success and n - 1 failures, because an earlier Job of the same pull request did not reach the outcome alone;
- a pull request that closed with no merge is a failure: n failures;
- a pull request that is still a draft has no outcome yet: its n lines stay out of the attempts, and the row counts them in `drafts_pending`.

Each `stopped` line of the watch row for a pull request (the name `row` with the value `watch`, #8183) is the outcome of one hand-off. The report takes one `drafted` line of that pull request out of the attempts for each such line, so one delivery counts one time. The group scores the lines that stay.

A line with no `pull`, from a Job before the field, takes the outcome of the newest delivery of its item. The window grade, its first passes and its efficiency per success take this score. The versions, the trend windows and the dashboard count the lines as written, where `drafted` is a success. With no `service.github_app.slug` the report reads no pull request, so a `drafted` line counts as the line says. A Job of the runner image before #6559 wrote `ready`, so a Job that ends during the rollout counts as `stopped`.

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
