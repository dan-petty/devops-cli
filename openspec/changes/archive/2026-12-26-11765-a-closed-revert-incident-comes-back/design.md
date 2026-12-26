# Design

## Context

See `proposal.md` - Why. `evaluate_revert_commit_triggers` scans the 20 newest commits of `main` (`src/devops_cli/roadmap/incident.py:1089-1091`), creates one `IncidentSignal` for each subject that starts with `revert` (`:1104`), and uses the class key `revert:<short_sha>` (`:1111`). `IncidentSignal` has no field that tells the alarm to keep a closed issue (`:249-273`). `raise_incident_alarm` reads all issues of the class marker with `search_issue_bodies` (`src/devops_cli/github/client.py:966-985`) and passes them to `_open_alarm`, which keeps only hits with `state == "open"` (`src/devops_cli/roadmap/incident.py:159-165`). When no open hit is held, the function creates a new issue (`:227-232`).

`IncidentSignal.post_repeat_comment` defaults to `True` (`src/devops_cli/roadmap/incident.py:271`). `_publish_incident_signals` builds the repeat text `Incident trigger ... remains active` (`:1249-1251`) and passes `post_repeat_comment` to `raise_incident_alarm` (`:1268`). The revert signal uses the default, so an open revert issue gets a repeat comment on the next run. `test_raise_incident_alarm_files_one_issue_and_comments_on_a_repeat` shows the repeat path for a class that keeps its comment (`tests/roadmap/test_roadmap_incident.py:928-1002`).

## Goals / Non-Goals

**Goals:**

- A revert class that already has an issue, open or closed, gets no new issue.
- A revert class writes no repeat comment on an open issue.
- Every non-revert incident class keeps its current rule that a closed issue does not stop a new issue.
- Keep the class key `revert:<short_sha>` and the 20-commit scan unchanged.

**Non-Goals:**

- Change the age window or scan of revert commits.
- Change `search_issue_bodies`, `_open_alarm`, or the repeat-comment rule of other classes.
- Change the warning ticket object-comment path.
- Close, reopen, or edit a closed revert issue.

## Decisions

### D1: Add a `file_once` policy to the signal and the alarm

Add `file_once: bool = False` to `IncidentSignal` and a `file_once: bool = False` keyword argument to `raise_incident_alarm`. In `_publish_incident_signals`, pass `file_once=signal.file_once`. When `file_once` is false, no branch changes, so every other class keeps the current behavior.

In `raise_incident_alarm`, keep the search hits in a local variable instead of passing the result directly to `_open_alarm`. After the existing open-issue lookup, including the `earlier` lookup, when no open issue is held and `file_once` is true, look for the oldest hit of any state whose body holds `marker` with a small helper such as `_any_alarm`. When that hit exists, return `Alarm(repo=repo, number=hit.number, filed=False, commented=False, body=hit.body or "")` without an assignee check, without calling `body()`, and without calling `client.create_issue`. `search_issue_bodies` already returns closed issues and their state (`src/devops_cli/github/client.py:279-290,966-985`), so this adds no request.

A revert signal stays in `repo`: `_publish_incident_signals` sets `moves` only for `_CLUSTER_ALERT_CLASSES` (`src/devops_cli/roadmap/incident.py:103-105,1256`), and `revert_on_main` is not in that set. Thus the `earlier` repository search does not apply to a revert class. If an open revert issue exists, the current open-issue branch still runs the commander assignment before its `post_repeat_comment` check, so an open revert issue without an assignee keeps the existing commander behavior.

### D2: Suppress the revert repeat comment through the existing flag

In `evaluate_revert_commit_triggers`, set `post_repeat_comment=False` on the `IncidentSignal` beside `file_once=True` (`src/devops_cli/roadmap/incident.py:1108-1119`). The existing open-issue branch in `raise_incident_alarm` writes the repeat comment only when `post_repeat_comment` is true (`:207-219`) and returns `commented=post_repeat_comment` (`:220-226`). With the flag false, the client receives no comment request and the alarm result reports `commented=False`.

`_publish_incident_signals` also calls `_comment_new_warning_objects` after the alarm (`src/devops_cli/roadmap/incident.py:1276`). That helper returns at its first line when `post_repeat_comment` is true (`:1293-1294`), and otherwise reads `signal.object_labels` (`:1296-1300`). A revert signal uses the default empty `object_labels` (`:272`) and its constructor does not set object labels (`:1108-1119`), so the helper has no objects and writes no comment. Keep that helper unchanged.

### D3: Keep the default policy for all other classes

`_open_alarm` stays as it is, with its `state == "open"` filter (`src/devops_cli/roadmap/incident.py:159-165`). The new `file_once` flag defaults to false on `IncidentSignal` and `raise_incident_alarm`, and only `evaluate_revert_commit_triggers` sets it to true. A probe (`grep -rhoE 'incident_class="[^"]+"' src/devops_cli | sort -u`) finds 7 incident classes in `src/devops_cli/roadmap/incident.py`: `ci_job_time`, `critical_alert`, `red_required_check`, `revert_on_main`, `slo_budget`, `slo_burn`, and `warning_alert`. Six keep `file_once=False`; `warning_alert` already sets `post_repeat_comment=False` (`:613`), and the others keep `post_repeat_comment=True`. A closed `slo_burn` issue therefore still triggers a new issue.

### D4: Keep the change under the function limits

`raise_incident_alarm` gains one lookup and one guard branch. Put the any-state lookup in a module-level helper beside `_open_alarm` so the function stays under the complexity and nesting caps in `CONTRIBUTING.md` Quality limits. The helper returns the oldest matching hit with no state filter, or `None`. No new setting, manifest, dependency, or egress is needed.

## Rejected alternatives

- **Make `_open_alarm` treat closed issues as held for every class.** `_open_alarm` is shared by every incident class (`src/devops_cli/roadmap/incident.py:159-165,198-200`). An SLO or critical alert can fire again after its issue closes, and the issue #11765 acceptance criteria keep the rule that a closed SLO issue does not stop a new issue. The policy must belong to the signal, not the shared open-issue check.
- **Filter revert commits by age or stop the scan after an issue exists.** `evaluate_revert_commit_triggers` reads the 20 newest commits (`src/devops_cli/roadmap/incident.py:1089-1091`). An age filter keeps filing a new issue for a closed class until the commit leaves the window, and an extra search per commit duplicates the issue search that `raise_incident_alarm` already makes. The signal and the alarm already have the class marker, so the policy belongs in the alarm path.
- **Reopen a closed revert issue or comment on it.** The requested behavior is no new issue and no repeat comment for a one-time event. Reopening changes the issue state and notifies the assignee again; a comment on a closed issue keeps the one-event class open in the notification path. Returning `Alarm(filed=False, commented=False)` writes nothing.
- **Write a new dedupe store or a separate revert-specific search.** `search_issue_bodies` already returns closed issues of the repository with their `state` (`src/devops_cli/github/client.py:279-290,966-985`), and `raise_incident_alarm` already receives those hits before it creates an issue (`src/devops_cli/roadmap/incident.py:198`). A second read or a store would add state and requests without a new source of truth.

## Risks / Trade-offs

- A revert commit that already has a closed issue among its class marker gets no new issue while it remains in the 20 newest commits. That is the requested behavior: a person or an agent can close the P0 issue for good. A later revert of the same change is a different commit and gets a different `revert:<short_sha>` class key, so it still files its own issue.
- The issue search returns closed issues too, so an old closed revert issue suppresses a new issue for the same class without another request. No migration or cleanup of old issues is needed.
- The change adds no live read and no state. The existing test suite proves the offline behavior.

## Open Questions

None.
