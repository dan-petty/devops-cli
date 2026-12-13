# Tasks

## 1. The search hit holds the assignees, and the client adds assignees (behavior)

- [x] 1.1 Write the failing tests `test_an_issue_search_hit_holds_the_logins_of_its_assignees` and `test_assignees_are_added_to_an_issue_in_one_post` in `tests/github/test_github_client.py`.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_client.py -k "assignees"`
- [x] 1.2 Add `assignees` to `IssueSearchHit` and `add_assignees` to `GitHubClient`.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_client.py`

## 2. An open incident issue gets the commander, and each episode writes one comment (behavior)

- [x] 2.1 Write the failing tests in `tests/roadmap/test_roadmap_incident.py`: an open issue with no assignee gets the commander, also on a repeat of one episode; an issue with an assignee keeps it; a 404 logs one warning and writes nothing; no commander sends no assignee request; two episodes write two comments, one episode writes one; a red check writes one comment for each head of `main`; two alerts of one class in one run write one comment; an older alert of a class after a newer one writes no third comment and raises no error. Change the text of `test_new_incident_issue_assigns_the_commander`, the second warning of `test_incident_issue_opens_when_github_cannot_assign_the_commander` and the start time of `test_an_alarm_that_stays_active_for_three_runs_posts_one_comment_without_the_summary`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py -k "assign or episode or red_check or three_runs or two_alerts or older_alert"`
- [x] 2.2 Write the failing test `test_a_state_comment_that_repeats_the_comment_of_another_login_writes_nothing` in `tests/roadmap/stores/test_job_comment_writer.py`. A state comment through `post_client_job_comment` repeats the comment of another login with the same text. The write returns False and sends no POST and no PATCH.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stores/test_job_comment_writer.py -k another_login`
- [x] 2.3 Add the open-issue assignee write and `_assignable_logins` to `raise_incident_alarm`, the episode fields to `IncidentSignal` and its triggers, the episode facts and text and `_newest_signal_of_each_class` to `run_incident_job`. Read the URL of a refused repeat with `getattr` in `write_job_comment`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py tests/roadmap/stores/test_job_comment_writer.py`

## 3. The dry run names the assignee write (behavior)

- [x] 3.1 Write the failing test `test_step_dry_run_names_the_assignee_write_on_an_open_issue_with_no_assignee` and the test `test_step_dry_run_names_no_assignee_write_without_a_commander` in `tests/commands/test_roadmap_step_incident.py`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k assignee`
- [x] 3.2 Add the assignee write and the open-issue condition of the assignee check to the plan of `src/devops_cli/roadmap/steps/incident.py`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py`

## 4. Documents

- [x] 4.1 Change the description of `roadmap.incident.commander` and `docs/CLUSTER.md`, add two Status History lines to ADR 0069, and generate `docs/CONFIGURATION.md` and `docs/ENV_VARS.md` again.
  - Verification: `$ uv run devops docs check` and `$ uv run pytest -n 0 tests/invariants/test_adr_records.py`

## Workflow follow-up

- Pending an agent: when the release is live in the cluster, and at the latest 7 days after, run `uv run devops roadmap step incident -R <sandbox> --confirm` against an open incident issue of a firing class with no assignee, and post in one comment on the item the output of `uv run devops gh issue view <number> --repo <sandbox> --json assignees`, which shows the commander login, and the link of the one new event comment that the next new episode of a class with an assignee writes.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
