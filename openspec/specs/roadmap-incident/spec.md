# roadmap-incident Specification

## Purpose

How `devops_cli.roadmap.incident` evaluates Alertmanager v2 alerts and SRE triggers to file and deduplicate P0 incident issues with safe allowlisted public text.

## Requirements

### Requirement: CI job-time alert files one P0 issue
The incident job SHALL file one P0 issue for a firing `CIJobTimeOverBudget` alert from Alertmanager API v2, using labels `type/bug`, `scope/ci`, `status/new`, and `priority/p0-critical`, and a title starting with `fix(ci):` containing the job name.

#### Scenario: First firing alert
- **WHEN** `run_incident_job` receives an active `CIJobTimeOverBudget` alert with labels `ci_workflow`, `ci_job`, and `ci_branch` and annotations `mean_seconds` and `limit_seconds` when no open issue holds its key
- **THEN** GitHub issue creation is called once with a `fix(ci):` title holding `ci_job` and labels `type/bug`, `scope/ci`, `status/new`, and `priority/p0-critical`

### Requirement: One issue for each CI job-time key
The incident job MUST keep one open issue for each `(ci_workflow, ci_job, ci_branch)` key of a `CIJobTimeOverBudget` alert. It MUST post one comment for each episode of the key, as an EVENT. The facts of the EVENT are the class key and the `startsAt` of the alert. The comment SHALL hold the `startsAt` of the alert, and no summary and no run time, because the body of the issue holds the summary.

#### Scenario: Repeated firing alert
- **WHEN** `run_incident_job` sees a repeating `CIJobTimeOverBudget` alert while an open issue already holds its marker
- **THEN** GitHub comment creation is called once and issue creation is called zero times

#### Scenario: An alarm that stays active for three runs
- **WHEN** the test `test_an_alarm_that_stays_active_for_three_runs_posts_one_comment_without_the_summary` runs `run_incident_job` three times, 11 minutes apart, while the alarm stays active
- **THEN** the job opens the issue once and posts one comment. The text of that comment holds the `startsAt` of the alert, and neither the summary of the issue body nor a run time

### Requirement: One alert files one issue
The incident job MUST file no second issue for a `CIJobTimeOverBudget` alert that also satisfies `critical_alert`.

#### Scenario: Critical severity on the CI alert
- **WHEN** `run_incident_job` receives a firing `CIJobTimeOverBudget` alert with `severity` `critical` older than `critical_alert_minutes`
- **THEN** GitHub issue creation is called once

### Requirement: Silenced alert files no issue
The incident job MUST file no issue and post no comment when a `CIJobTimeOverBudget` alert matches an active Alertmanager silence.

#### Scenario: Silenced alert
- **WHEN** `run_incident_job` receives a `CIJobTimeOverBudget` alert matched by an active silence
- **THEN** issue creation and comment creation are each called zero times

### Requirement: Allowed alert labels
`ALLOWED_ALERT_LABELS` SHALL include `ci_workflow`, `ci_job`, and `ci_branch`, and public incident bodies SHALL omit alert labels outside `ALLOWED_ALERT_LABELS`.

#### Scenario: Public text
- **WHEN** `run_incident_job` files an issue for a `CIJobTimeOverBudget` alert with `ci_workflow`, `ci_job`, `ci_branch`, and an extra unlisted label
- **THEN** the issue body includes `ci_workflow`, `ci_job`, and `ci_branch`, excludes the extra label, and the title holds the job name

### Requirement: Cluster-wide incident triggers run in one repository

The step `devops roadmap step incident` SHALL evaluate the Alertmanager triggers of the cluster for the first repository of `service.repos`, or for the repository of `--repo`, and SHALL evaluate no repository trigger and no SLO-budget trigger. `roadmap.incident.issue_repo` can name another managed repository for the issues of the cluster alerts.

#### Scenario: Active CI job-time alert across two repositories

- **WHEN** the test `test_step_files_ci_alert_only_in_first_repo` runs the step with `--confirm` in mode `on` while `service.repos` holds two repositories and Alertmanager serves one unsilenced `CIJobTimeOverBudget` alert
- **THEN** one P0 issue is created in `repos[0]` and no request goes to `repos[1]`

#### Scenario: The step evaluates no repository trigger

- **WHEN** the test `test_step_evaluates_no_repository_trigger` runs the step with `run_incident_job` patched to record its arguments
- **THEN** the call holds `include_repo_triggers=False` and `include_slo_triggers=False`

### Requirement: Cluster manifest enables incident polling and egress
`roadmap.incident.alertmanager_url` of `k8s/devops/configmap.yaml` SHALL name Alertmanager on TCP `9093`, with mode `"on"`. CronJob `roadmap-incident` SHALL set `DEVOPS_CLI_PROMETHEUS_URL` and mount the Sloth specs for `--slo-dir`. `roadmap-incident-egress` SHALL admit its pods to namespace `monitoring` on TCP `9093` and `9090` only, and the Service policy SHALL admit no TCP `9093`.

#### Scenario: Cluster configuration validation
- **WHEN** `devops k8s lint k8s/devops` runs, and `kubectl apply --dry-run=server` runs on the CronJob, the ConfigMap and the NetworkPolicy that `kustomize build k8s/devops` renders
- **THEN** each passes, and the API server accepts each object

### Requirement: The incident row reads no Alertmanager state

The `incident` row SHALL call `run_incident_job` with `include_global_triggers=False` in every repository of `service.repos`.

#### Scenario: The incident row runs in each repository

- **WHEN** the test `test_incident_row_sends_no_alertmanager_request` runs the `incident` row for each repository of `service.repos` with `run_incident_job` patched to record its arguments
- **THEN** each call holds `include_global_triggers=False` and the row sends no Alertmanager request

### Requirement: The incident row keeps its repository triggers when Alertmanager refuses the connection

The `incident` row SHALL evaluate the required-check and revert-commit triggers of its repository when the Alertmanager read raises.

#### Scenario: Alertmanager refuses the connection

- **WHEN** the test `test_incident_repo_triggers_survive_alertmanager_connect_error` runs the `incident` row of `service.repos[0]` with `fetch_alertmanager_state` patched to raise `httpx2.ConnectError`
- **THEN** the row calls `evaluate_required_check_triggers` and `evaluate_revert_commit_triggers` and returns a success outcome

### Requirement: Incident row clones and feeds repository SLO budgets
The `incident` row MUST set `needs_clone=True`, and `_run_incident_adapter` SHALL pass 28-day `slo_budget_states` (`slo`, `budget_used_percent`, `events`) read from the clone into `run_incident_job` with `include_global_triggers=False` and `include_slo_triggers=True`.

#### Scenario: Spent repository SLO budget triggers incident signal
- **WHEN** `_run_incident_adapter` runs with a clone path while `read_slo_budgets` returns a spent SLO (`web/requests-availability`, `budget_used_percent=100.0`, `events=100`)
- **THEN** `run_incident_job` receives `slo_budget_states` with `slo`, `budget_used_percent`, and `events`, and `evaluate_slo_budget_triggers` emits signal `slo_budget`

### Requirement: A CronJob runs the incident step

CronJob `roadmap-incident` SHALL run `devops roadmap step incident --confirm` every 10 minutes, one run at a time, with a Job deadline under 10 minutes.

#### Scenario: The rendered CronJob
- **WHEN** `kubectl apply --dry-run=server` runs on the CronJob that `kustomize build k8s/devops` renders
- **THEN** the API server accepts it

### Requirement: The incident step reads no shared state

The step `devops roadmap step incident` SHALL read no key of `valkey-roadmap` and SHALL install no shared request window, so a missing sentinel, a store that is down or a Service that crash-loops cannot stop it.

#### Scenario: The store holds no sentinel

- **WHEN** the test `test_step_opens_the_issue_while_the_store_has_no_sentinel` runs the step with `--confirm` in mode `on` while a critical alert fires and the tier of the roadmap state is a Valkey that holds no `roadmap:v1:sentinel`
- **THEN** the step exits 0, opens the incident issue, sends no command to the store and leaves no request gate

#### Scenario: A run with no signal

- **WHEN** the test `test_step_with_no_signal_sends_no_github_request` runs the step while Alertmanager serves no alert
- **THEN** the step sends the two Alertmanager reads and no GitHub request

### Requirement: The incident step writes only in mode on with confirm

The step SHALL write only when `roadmap.incident.mode` is `on` and `--confirm` is given. Without `--confirm` it SHALL plan, mode `off` SHALL send no request, and `--dry-run` SHALL send no request.

#### Scenario: Mode on without confirm

- **WHEN** the test `test_step_without_confirm_writes_nothing` runs the step in mode `on` with no `--confirm` while a critical alert fires
- **THEN** the step prints the signal and sends no write to GitHub

#### Scenario: Dry run

- **WHEN** the test `test_step_dry_run_sends_no_request` runs the step with `--dry-run`
- **THEN** the step prints the planned requests and sends no request

### Requirement: A failed Alertmanager read fails the incident step

The step SHALL print one error line and exit 1 when the Alertmanager read fails, so the Job of the CronJob ends `Failed`. Each Alertmanager read SHALL wait at most `CONST_ROADMAP_INCIDENT_ALERTMANAGER_TIMEOUT_SECONDS` for an answer, so a read with no answer fails the step before `activeDeadlineSeconds` of the Job stops the pod.

#### Scenario: Alertmanager refuses the connection

- **WHEN** the test `test_step_exits_1_when_alertmanager_refuses` runs the step while the Alertmanager read raises `httpx2.ConnectError`
- **THEN** the step exits 1 and opens no issue

#### Scenario: Alertmanager sends no answer

- **WHEN** the test `test_step_exits_1_when_alertmanager_does_not_answer` runs the step with a short read bound against a loopback listener that takes the connection and sends no answer
- **THEN** the step prints one error line that names the timeout and exits 1

### Requirement: The incident commander is the assignee of a new incident issue

`raise_incident_alarm` SHALL send the login of `roadmap.incident.commander` as the only entry of `assignees` when it opens an incident issue and GitHub can assign that login in the repository, and SHALL send no `assignees` when the setting is empty. A later run that finds the commander on the open issue SHALL send no assignee check.

#### Scenario: A new incident issue with a commander

- **WHEN** the test `test_new_incident_issue_assigns_the_commander` runs `run_incident_job` in mode `on` with `commander` set while a trigger fires, and the assignee check answers 204
- **THEN** the issue POST holds `assignees` with the one login of the commander, and the repeat run sends no assignee check

#### Scenario: No commander

- **WHEN** the test `test_incident_issue_without_commander_sends_no_assignees` runs `run_incident_job` in mode `on` with no `commander`
- **THEN** the issue POST holds no key `assignees`

### Requirement: The incident issue opens when GitHub cannot assign the commander

GitHub refuses a new issue with HTTP 422 when it cannot assign a login of `assignees`. Thus, before the issue POST, `raise_incident_alarm` SHALL read `GET /repos/{repo}/assignees/{login}` ("Check if a user can be assigned") for each login. On a 404 it SHALL open the issue without that login and log a warning that names the login and the repository.

#### Scenario: GitHub cannot assign the commander

- **WHEN** the test `test_incident_issue_opens_when_github_cannot_assign_the_commander` runs `run_incident_job` two times in mode `on` with `commander` set while a trigger fires, and the assignee check answers 404
- **THEN** the issue opens, its POST holds no key `assignees`, and one warning names the login and the repository. The second run checks the login again, sends no assignee write and logs one more warning that names the open issue

### Requirement: A search hit holds the assignees of its issue

`IssueSearchHit` SHALL hold the logins of the `assignees` that the GitHub issue search gives for each issue, and `GitHubClient.add_assignees` SHALL send one `POST /repos/{repo}/issues/{number}/assignees` with the logins.

#### Scenario: Search hits with and without an assignee

- **WHEN** the test `test_an_issue_search_hit_holds_the_logins_of_its_assignees` reads a search answer with one issue that has the assignee `octocat` and one issue with no assignee
- **THEN** the first hit holds `("octocat",)` in `assignees` and the second hit holds `()`

#### Scenario: One assignee write

- **WHEN** the test `test_assignees_are_added_to_an_issue_in_one_post` calls `add_assignees` with the login `octocat` for issue 158
- **THEN** the client sends one `POST /repos/octocat/Hello-World/issues/158/assignees` with the body `{"assignees": ["octocat"]}`

### Requirement: An open incident issue with no assignee gets the commander

When a signal finds an open incident issue of its class and that issue has no assignee, `raise_incident_alarm` SHALL check each login of `roadmap.incident.commander` with `GET /repos/{repo}/assignees/{login}`. It SHALL add each login that GitHub can assign with `POST /repos/{repo}/issues/{number}/assignees`. It SHALL do this also when the event comment is a repeat that the store does not write.

#### Scenario: A page on an open issue with no assignee

- **WHEN** the test `test_open_incident_issue_with_no_assignee_gets_the_commander` runs `run_incident_job` in mode `on` with `commander` set against an open incident issue of the signal class with no assignee
- **THEN** the client sends one assignee check and one `POST /repos/<repo>/issues/<number>/assignees` with the body `{"assignees": ["octocat"]}`

#### Scenario: A repeat of one episode

- **WHEN** the test `test_a_repeat_of_one_episode_writes_no_comment_and_still_assigns_the_commander` runs the job with no commander, then with the commander and the same alert, against an open incident issue with no assignee
- **THEN** the job writes one event comment in all, and the second run sends one assignee write with the commander login

### Requirement: An open incident issue with an assignee keeps its assignees

The incident job SHALL send no assignee check and no assignee write to an open incident issue that has one or more assignees.

#### Scenario: An open issue with an assignee

- **WHEN** the test `test_open_incident_issue_with_an_assignee_keeps_its_assignees` runs the job with `commander` set against an open incident issue that has one assignee
- **THEN** the job sends no assignee check and no assignee write

### Requirement: An open incident issue gets no login that GitHub cannot assign

When GitHub answers 404 to the assignee check of a login for an open incident issue, the incident job SHALL send no assignee write. It SHALL log one warning that names the login, the repository and the issue.

#### Scenario: GitHub cannot assign the commander

- **WHEN** the test `test_open_incident_issue_stays_without_an_assignee_that_github_cannot_assign` runs the job with `commander` set against an open incident issue with no assignee, and the assignee check answers 404
- **THEN** the job sends no assignee write and logs one warning that names the login, the repository and the issue

### Requirement: An open incident issue gets no assignee without a commander

With no `roadmap.incident.commander`, the incident job SHALL send no assignee check and no assignee write to an open incident issue.

#### Scenario: No commander

- **WHEN** the test `test_open_incident_issue_gets_no_assignee_without_a_commander` runs the job with no `commander` against an open incident issue with no assignee
- **THEN** the job sends no assignee check and no assignee write

### Requirement: Each episode of an alert writes one event comment

The incident job SHALL add the Alertmanager `startsAt` of an alert to the facts of the event comment of its class as the episode. The comment SHALL name the `startsAt`.

#### Scenario: Two episodes of one class

- **WHEN** the test `test_two_episodes_of_one_class_write_two_event_comments` runs the job two times against one open incident issue with an assignee. The two runs see two alerts of one class with different `startsAt` values
- **THEN** the job writes two event comments, and each comment names the `startsAt` of its alert

#### Scenario: One episode in two runs

- **WHEN** the test `test_one_episode_of_one_class_writes_one_event_comment` runs the job two times with one alert of one class and one `startsAt`
- **THEN** the job writes one event comment

### Requirement: The episode of a red check is the head commit of main

The incident job SHALL add the head commit of `main` to the facts of the event comment of a red required check as the episode. The comment SHALL name the commit and its commit date.

#### Scenario: Two red-check runs on one commit

- **WHEN** the test `test_a_red_check_writes_one_event_comment_for_each_head_of_main` runs the job two times for a red required check at one head commit of `main`. Then it runs the job one more time after the head commit changes
- **THEN** the job writes one event comment for the first two runs and a second event comment after the head changes. Each comment names the date of its commit

### Requirement: Two signals of one class in one run write for the newest

When two signals of one class fire in one run, the incident job SHALL write for the signal that started last only.

#### Scenario: Two alerts of one class in one run

- **WHEN** the test `test_two_alerts_of_one_class_in_one_run_write_one_comment_for_the_newest` runs the job two times while two alerts of one class fire, in the other order on the second run
- **THEN** the job writes one event comment, which names the newer `startsAt`

#### Scenario: The older alert of a class fires alone again

- **WHEN** the test `test_an_older_alert_of_a_class_after_a_newer_one_writes_no_third_comment` runs the job three times while the alerts of one class are the older alert, then both alerts, then the older alert
- **THEN** the job writes two event comments, one for each `startsAt`, and the third run writes no comment and raises no error

### Requirement: The dry run names the assignee write

With `roadmap.incident.commander` set in mode `on`, `devops roadmap step incident --dry-run` SHALL name the assignee check and the assignee write. The check SHALL have the condition: no open issue holds the class marker, or the open issue has no assignee. The write SHALL have the condition: the open issue has no assignee, and GitHub can assign the commander. With no commander, the dry run SHALL name neither. The dry run SHALL send no request.

#### Scenario: Dry run with a commander

- **WHEN** the test `test_step_dry_run_names_the_assignee_write_on_an_open_issue_with_no_assignee` runs the step with `--dry-run` in mode `on` with `commander` set
- **THEN** the output names `GET /repos/<repo>/assignees/<login>` and `POST /repos/<repo>/issues/<number>/assignees` with their conditions, and the step sends no request

#### Scenario: Dry run with no commander

- **WHEN** the test `test_step_dry_run_names_no_assignee_write_without_a_commander` runs the step with `--dry-run` in mode `on` with no `commander`
- **THEN** the output names no assignee request, and the step sends no request

### Requirement: Warning alerts file one P2 ticket without repeat comments
The incident step SHALL emit `warning_alert` for an unsilenced warning alert (excluding `Watchdog`) active for at least `roadmap.incident.triggers.warning_alert_minutes` (default 15), keyed by `alertname`, `namespace`, and `node`. It SHALL file one issue with labels `type/bug`, `scope/monitoring`, `status/new`, and `priority/p2-medium`, no assignee, alert summary/description/`runbook_url` in the body, and no repeat comments while open.

#### Scenario: Unsilenced warning alert files one P2 ticket
- **WHEN** `uv run pytest tests/commands/test_roadmap_step_incident.py -k warning_ticket` runs two passes with one unsilenced warning alert active for 20 minutes
- **THEN** one P2 issue with no assignee is created in `service.repos[0]`, no request targets `service.repos[1]`, and the second pass posts no repeat comment

### Requirement: Plan mode logs each planned incident signal at INFO
In mode `plan`, `run_incident_job` SHALL log one INFO line for each planned signal containing its `incident_class` and `class_key`.

#### Scenario: Two planned warning signals log two INFO lines
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_incident.py -k plan_mode_logs_info` runs `run_incident_job` in mode `plan` with two distinct warning alerts
- **THEN** two INFO lines are logged, each containing `warning_alert` and its `class_key`

### Requirement: A failed Alertmanager read raises ServiceRequestError
`fetch_alertmanager_state` and `fetch_alertmanager_silences` SHALL raise `ServiceRequestError`, with the error code `SERVICE_REQUEST_ERROR` and exit status 1, when Alertmanager refuses the connection or answers a read with a failed status. The message SHALL name the service `Alertmanager`, the attempts, and the HTTP status or the network error. For a network error, it SHALL name the setting `roadmap.incident.alertmanager_url`. No raw `httpx2` error SHALL leave either function.

#### Scenario: A read of alerts or silences fails
- **WHEN** `uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py -k alertmanager_read_that_fails` runs a refused connection and a 503 reply for the alerts read and for the silences read
- **THEN** each case raises `ServiceRequestError` with the code `SERVICE_REQUEST_ERROR`, exit status 1, the service `Alertmanager` and 1 attempt, and the message of the refused connection holds `roadmap.incident.alertmanager_url`

### Requirement: A Sloth page alert files an incident only with enough events
The incident step SHALL file an incident for an unsilenced `sloth_severity="page"` alert only when it fired for `burn_rate_hours` or more and its series holds `min_events` events or more in the 28-day window. It SHALL count them with the total query of the spec in `--slo-dir`, sent to `prometheus.url`, for the labels that the query groups by. Another `sloth_severity` SHALL file nothing.

#### Scenario: A page alert with enough events files one incident
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k enough_events` runs the step while a page alert fires for 90 minutes and its series holds 20 events
- **THEN** one issue opens with the title `fix(monitoring): incident on SLO roadmap-service/rounds, trigger 1`

#### Scenario: A single failed event files nothing
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k single_failed_event` runs the step while the series of the alert holds 1 event and another series of the SLO holds 500
- **THEN** no issue opens

#### Scenario: A young page alert and a ticket alert read no events
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k no_trigger` runs the step with a page alert of 30 minutes, and with a ticket alert
- **THEN** the step sends no Prometheus query and opens no issue

### Requirement: The incident step fails when it cannot count the events
When `prometheus.url` is not set, the Prometheus read fails, or `--slo-dir` holds no spec with the `sloth_id` of a page alert, the step SHALL file no incident for that alert, SHALL file the incidents of the signals that it could judge, and SHALL then exit 1 with one error line.

#### Scenario: Prometheus refuses the read, or no spec matches
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k cannot_count` runs the step while such a page alert and a critical alert fire
- **THEN** the issue of the critical alert opens and the step exits 1

#### Scenario: A later alert after a failed count
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k after_a_failed_count` runs the step while Prometheus refuses the count of the first SLO
- **THEN** the incident of the second SLO opens, the refused count is read one time, and the step exits 1

#### Scenario: No Prometheus URL
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k without_a_prometheus_url` runs the step with no `prometheus.url`
- **THEN** the step exits 1 and the error names `prometheus.url`

#### Scenario: Dry run
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k events_read` runs the step with `--dry-run` while `prometheus.url` is set
- **THEN** the output names the Prometheus read, and the step sends no request

### Requirement: A Sloth page alert needs more than one failed event
The incident of a Sloth page alert SHALL be filed only when the error query of its spec, over `burn_rate_hours` and rounded, counts 2 or more for its series. For a counter SLI these are the failed events of that time. For `runner-jobs/duration` these are the slow Jobs that ended in that time.

#### Scenario: One failed event in the last hour
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k in_the_last_hour` runs the step while the series holds 500 events and 1 failed event
- **THEN** no issue opens

#### Scenario: A repo label that is no repository
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k no_repository_name` runs the step for an alert with the `repo` label `other`
- **THEN** the incident opens, names a repository that is not public, and reads no repository

### Requirement: The incident names only a public repository
The body of the incident of a Sloth page alert with a `repo` label SHALL name the repository only when GitHub says that it is public. A private repository, and a failed read, SHALL read as a repository that is not public.

#### Scenario: A public and a private repository
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k public_repository` runs the step for a public and for a private repository
- **THEN** the body names the public repository, and it does not name the private one

### Requirement: A failed required check lists each failed check and its failed step
The body of a new incident of a failed required check SHALL list each failed check of the same head commit with the failed steps of its GitHub Actions job. The checks that no rule requires SHALL come first, because a required check that joins other jobs names no cause. A check with no job of GitHub Actions SHALL keep its entry.

#### Scenario: Gate check with one failed child job
- **WHEN** a required check `CI gate` failed on the head commit of `main`, and the job `K8s / Validate` with the failed step `Run kubeconform` failed on the same commit
- **THEN** the body lists `K8s / Validate` with the step `Run kubeconform`, and then `CI gate` with its failed step

### Requirement: Failed job log lines are bounded, sanitized and fenced
The body of a new incident SHALL hold the last 10 error lines of the log of each failed job, for the first 5 jobs. A failed step has these error lines: each line that names an error or a failure, the last output line, and the line of GitHub for the failure. A line of the script of the step SHALL be no error line. Each line SHALL go through `sanitize_public_text` and SHALL then have at most 500 characters. The lines of a job SHALL stand in a fence that no line of the log can close.

#### Scenario: Sanitized and capped log lines
- **WHEN** the log of a failed job holds 26 error lines, and one of the last lines holds a secret value that `sanitize_public_text` masks
- **THEN** the body holds the last 10 error lines in a fenced code block, and the masked text stands in place of the secret value

#### Scenario: Cause with no word for an error
- **WHEN** the last output line of a failed step is `✗ 1 manifest does not resolve`, and a step before it, which passed, wrote `the last download failed`
- **THEN** the body holds the line of the failed step, and not the line of the step that passed

#### Scenario: More than five failed jobs
- **WHEN** 7 jobs failed on the head commit
- **THEN** the body lists each of the 7 jobs with its failed step, and the incident job reads the log of 5 jobs

### Requirement: A missing job log leaves the incident in place
When GitHub gives no job or no job log, or when the log names no error, the incident job SHALL still file the incident. The entry of the job SHALL give the reason.

#### Scenario: GitHub gives no log
- **WHEN** GitHub refuses the read of the log of a failed job
- **THEN** the incident job files the incident, no error escapes, and the entry of the job says that the log is not available

### Requirement: Only a new incident reads the failed jobs
The incident job SHALL read the failed jobs and their logs only for the body of a new issue. A run that finds the incident open SHALL send no such request. When more than one required check failed on the commit, the run SHALL read each log one time.

#### Scenario: The incident is open
- **WHEN** the check is still red and the incident of its class is open
- **THEN** the run reads no job and no log

#### Scenario: Two required checks failed on one commit
- **WHEN** two required checks failed on the head commit, and the run opens one incident for each
- **THEN** the body of each incident holds the same evidence, and the run reads each log one time

### Requirement: Closed revert issue stops a new issue
The incident job SHALL file no new issue for a revert class when an issue of that class exists in the repository, whether open or closed.

#### Scenario: Closed revert issue
- **WHEN** a test runs the incident alarm path for a revert signal and the GitHub issue search returns only a closed issue that holds the class marker
- **THEN** the GitHub client receives no `create_issue` call and the run result lists no opened issue

### Requirement: A revert class writes no repeat comment
The incident job SHALL write no repeat comment for a revert class, also when an open issue of the class holds the class marker.

#### Scenario: Open revert issue on a repeat run
- **WHEN** a test runs the incident job two times for one revert signal while an open issue holds the class marker
- **THEN** the GitHub client receives no comment request, the run result lists no commented issue, and the alarm result has `commented` set to false

### Requirement: A non-revert class still files after a closed issue
For each incident class other than `revert_on_main`, the incident job SHALL file a new issue when the search returns only a closed issue of the class and no open issue holds the class marker.

#### Scenario: Closed SLO issue
- **WHEN** a test runs the incident alarm path for an SLO signal and the GitHub search returns only a closed issue that holds the class marker
- **THEN** the GitHub client receives one `create_issue` call

### Requirement: An unfinished run or a recent first attempt files no incident
The incident job SHALL file no incident for a red required check of `main` whose GitHub Actions workflow run GitHub has not completed, whatever the attempt number. It SHALL file no incident for such a check whose workflow run completed in its first attempt less than 15 minutes before the evaluation. It SHALL file the incident for a check whose completed workflow run is in its second or later attempt, and for a check whose first attempt completed 15 minutes or more before the evaluation.

#### Scenario: First attempt completed 5 minutes ago
- **WHEN** `evaluate_required_check_triggers` runs for a red required check of `main` whose workflow run holds `run_attempt` 1 and `status` `completed` with an `updated_at` 5 minutes before `now`
- **THEN** the function returns no signal for that check

#### Scenario: Workflow run not completed
- **WHEN** `evaluate_required_check_triggers` runs for a red required check of `main` whose workflow run holds `run_attempt` 1, `status` `in_progress` and an `updated_at` 1 minute before `now`
- **THEN** the function returns no signal for that check

#### Scenario: Second attempt in progress
- **WHEN** `evaluate_required_check_triggers` runs for a red required check of `main` whose workflow run holds `run_attempt` 2 and `status` `in_progress`
- **THEN** the function returns no signal for that check

#### Scenario: Second attempt completed
- **WHEN** `evaluate_required_check_triggers` runs for a red required check of `main` whose workflow run holds `run_attempt` 2 and `status` `completed` with an `updated_at` 5 minutes before `now`
- **THEN** the function returns one signal for that check

#### Scenario: First attempt completed 15 minutes ago
- **WHEN** `evaluate_required_check_triggers` runs for a red required check of `main` whose workflow run holds `run_attempt` 1 and `status` `completed` with an `updated_at` 15 minutes before `now`
- **THEN** the function returns one signal for that check

### Requirement: A red required check with no workflow run files the incident
When the check run names no check suite, when no workflow run of the head commit holds that check suite, when the workflow run holds no end time, or when the read of the workflow runs fails, the incident job SHALL file the incident for the red required check as it does when no rerun can start.

#### Scenario: Check run with no check suite
- **WHEN** `evaluate_required_check_triggers` runs for a red required check of `main` whose check run holds no `check_suite`, and the workflow runs of the head commit hold no run for it
- **THEN** the function returns one signal for that check

#### Scenario: The workflow-run read fails
- **WHEN** `evaluate_required_check_triggers` runs for a red required check of `main` whose check run holds a check suite, and GitHub refuses the read of the workflow runs of the head commit
- **THEN** the function returns one signal for that check and no error escapes
