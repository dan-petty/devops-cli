# Spec delta: roadmap-incident

## MODIFIED Requirements

### Requirement: One issue for each CI job-time key
The incident job MUST keep one open issue for each `(ci_workflow, ci_job, ci_branch)` key of a `CIJobTimeOverBudget` alert. It MUST post one comment for each episode of the key, as an EVENT. The facts of the EVENT are the class key and the `startsAt` of the alert. The comment SHALL hold the `startsAt` of the alert, and no summary and no run time, because the body of the issue holds the summary.

#### Scenario: Repeated firing alert
- **WHEN** `run_incident_job` sees a repeating `CIJobTimeOverBudget` alert while an open issue already holds its marker
- **THEN** GitHub comment creation is called once and issue creation is called zero times

#### Scenario: An alarm that stays active for three runs
- **WHEN** the test `test_an_alarm_that_stays_active_for_three_runs_posts_one_comment_without_the_summary` runs `run_incident_job` three times, 11 minutes apart, while the alarm stays active
- **THEN** the job opens the issue once and posts one comment. The text of that comment holds the `startsAt` of the alert, and neither the summary of the issue body nor a run time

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

## ADDED Requirements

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
