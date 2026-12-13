# Proposal: #9613

## Why
#9613: the incident job assigns `roadmap.incident.commander` only when it opens a new incident issue. When an open incident issue already holds the class of a signal, `raise_incident_alarm` writes the repeat comment only. It does not read the assignees of the issue, so an issue that opened before the setting, or without the login, stays with no assignee, and GitHub sends the commander no "assigned" notification.

The repeat comment does not help either. Its facts are only `{"class_key": ...}`, so after the first repeat comment a later page of the same class writes no comment, and GitHub notifies nobody. A page on such an issue makes no change on GitHub.

## What Changes
- `IssueSearchHit` holds the logins of the `assignees` that the issue search gives, and `GitHubClient.add_assignees` sends `POST /repos/{repo}/issues/{number}/assignees` ("Add assignees to an issue").
- `raise_incident_alarm` adds each commander login that GitHub can assign to an open incident issue with no assignee, before the repeat comment and also when the comment is a repeat that the store does not write. An open issue with an assignee keeps its assignees. A login that GitHub cannot assign logs one warning and adds nothing.
- `IncidentSignal` gets an episode: the Alertmanager `startsAt` of an alert, and the head commit of `main` for a red required check. `run_incident_job` adds the episode to the event facts, and the comment names the episode (the start of the alert, or the commit and its date), so the repeat guard of the store reads a new episode as a new text. A class with no start of its own (SLO budget, revert commit) keeps the facts of its class only.
- When two signals of one class fire in one run, the job writes for the signal that started last only, so two episodes never take turns as the last episode of the class.
- `write_job_comment` reads the URL of a refused repeat with `getattr`, as it reads the URL of the last event comment. The client comment model has no `url`. An older alert of a class that fires again after a newer one reaches this path, and the run must not stop with an error.
- The dry run of `devops roadmap step incident` names the assignee check and the assignee write on an open issue with no assignee, with their conditions.
- The description of `roadmap.incident.commander` and `docs/CLUSTER.md` state the open-issue assignee and the episodes. The change adds two Status History lines to ADR 0069, for the open-issue assignee and its requests. `devops docs generate` writes `docs/CONFIGURATION.md` and `docs/ENV_VARS.md` again.

The change alters the observable behavior of the incident job and of a dry run, so it carries a delta of the capability `roadmap-incident`.

## Capabilities
- `roadmap-incident`: modifies "One issue for each CI job-time key", "The incident commander is the assignee of a new incident issue" and "The incident issue opens when GitHub cannot assign the commander"; adds the open-issue assignee, the episode comments, the search-hit assignees and the dry-run assignee write.

## Impact
- The CronJob `roadmap-incident` and the Service row `incident` send 1 assignee check and 1 assignee write for each page on an open incident issue with no assignee, while `roadmap.incident.commander` is set. The check needs Issues read and the write needs Issues write. The issue create already needs Issues write, so the token needs no new permission. Issue #9554 lists the request set of the incident step token, and it must also name the assignee write.
- On the first run after the release, each open incident issue of an alert class or a red-check class gets one new event comment, because its facts now hold the episode. This comment notifies the assignee one time.
- The change fits one pull request.

## Feasibility
Confirmed on `origin/main` at `1fe7a1677`:
- `src/devops_cli/roadmap/incident.py:103-121` writes the event comment on the open issue and reads no assignee. Only the new-issue path at `:122-132` checks `can_be_assigned`.
- `src/devops_cli/roadmap/stores/job_comments.py:157-159` skips an event comment whose facts hash equals the last event hash of the key, and `run_incident_job` passes `facts={"class_key": signal.class_key}`.
- `src/devops_cli/github/client.py:256-265`: `IssueSearchHit` drops the `assignees` that the search answer holds.
- `src/devops_cli/roadmap/incident.py:326` sets `occurred_at` to the `startsAt` of an alert, and `:458` sets it to the run time for a red check.
- The issue does not name one more fact: `refused_repeat` (`src/devops_cli/roadmap/stores/comment_repeat.py:88`) refuses a comment of a job whose fingerprint equals a recent comment of the same job in the trailing run, and the fingerprint leaves out the facts hash and each commit SHA. A new facts hash with the same text is thus refused for 7 days. So the comment names the start of the alert, or the commit date of a red check. The test helper serves the comments with `created_at`, so the guard runs in the tests.
- The GitHub REST document "Add assignees to an issue" gives `POST /repos/{owner}/{repo}/issues/{issue_number}/assignees` with the body `{"assignees": [...]}`, and says that GitHub keeps the assignees that the issue has.

## Existing Tool Considered
gidgethub, the GitHub session library of the project (ADR 0006), sends the request through `GitHubSession.rest`, with its quota ledger and its error classes. No new tool or library is necessary. The library covers the request only: the rule of when to add the commander and the episode key stay project code (one model field, one client method, one helper). Cost to build: about 20k tokens and 1 hour. The change deletes no internal code; it folds the assignee check of the new-issue path into `_assignable_logins`, which both paths use.
