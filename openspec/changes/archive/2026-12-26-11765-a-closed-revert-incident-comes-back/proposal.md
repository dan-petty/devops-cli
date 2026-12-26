# Proposal: #11765

## Why

The incident job files a P0 issue for each revert commit among the 20 newest commits of `main`, keyed by `revert:<short_sha>` (#11765). When a person or an agent closes that issue, the next run finds only open issues and files a new one for the same commit (`src/devops_cli/roadmap/incident.py:159-165,198-232`). The job also writes an "Incident trigger ... remains active" comment on an open revert issue (`src/devops_cli/roadmap/incident.py:1249-1268`), although a revert commit is one event and not an active state.

## What Changes

- Add a `file_once` policy to `IncidentSignal` and `raise_incident_alarm`. With `file_once=True`, an issue whose body holds the class marker, open or closed, stops a new issue. An open issue keeps the commander assignment and gets no repeat comment when `post_repeat_comment=False`.
- Set `file_once=True` and `post_repeat_comment=False` on the `revert_on_main` signal. Keep its class key `revert:<short_sha>` and its 20-commit scan unchanged.
- Leave the other 6 incident classes unchanged: `ci_job_time`, `critical_alert`, `red_required_check`, `slo_budget`, `slo_burn` and `warning_alert`. A probe (`grep -rhoE 'incident_class="[^"]+"' src/devops_cli | sort -u`) finds 7 classes in `src/devops_cli/roadmap/incident.py`; only `revert_on_main` becomes a one-time class. The other classes keep `file_once=False`, so a closed SLO issue does not stop a new issue.
- The change alters observable issue and comment behavior of the incident job, so it has a spec delta in `roadmap-incident`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-incident`: a closed issue of a revert class stops a new issue, a revert class writes no repeat comment, and non-revert classes keep their rule for closed issues.

## Impact

- Changed source: `src/devops_cli/roadmap/incident.py`.
- Tests: `tests/roadmap/test_roadmap_incident.py`, with the incident command tests as regression checks.
- No change to `docs/CLUSTER.md`, `docs/guidelines/sre.md`, alert rules, manifests, settings, dependencies or network egress.

## Feasibility

**Premise verdict:** holds

- `evaluate_revert_commit_triggers` reads `/repos/{repo}/commits?sha=main&per_page=20` (`src/devops_cli/roadmap/incident.py:1089-1091`), matches a subject that starts with `revert` (`:1104`), and builds one signal for each matching commit with class key `revert:<short_sha>` (`:1111`). It reads no age and no earlier issue (`:1097-1120`).
- `_open_alarm` accepts only hits with `state == "open"` (`src/devops_cli/roadmap/incident.py:159-165`). `search_issue_bodies` returns every issue of the repository, open or closed, whose body holds the marker (`src/devops_cli/github/client.py:966-985`). `raise_incident_alarm` files a new issue when no open issue is held (`src/devops_cli/roadmap/incident.py:198-232`), so a closed revert issue returns on the next run.
- `IncidentSignal.post_repeat_comment` defaults to `True` (`src/devops_cli/roadmap/incident.py:271`), and `_publish_incident_signals` builds the "remains active" text (`:1249-1251`) and passes it to `raise_incident_alarm` (`:1268`). `evaluate_revert_commit_triggers` does not set `post_repeat_comment=False` (`:1108-1119`), so an open revert issue gets the comment.
- `search_issue_bodies` returns `IssueSearchHit.state` for both states (`src/devops_cli/github/client.py:279-290`), so the job can tell an open issue from a closed one with the existing read and no extra request.
- The class census above ran on the checkout and found 7 distinct `incident_class` values. One pull request closes #11765; the change has no dependency.

## Existing Tool Considered

The alternatives check in #11765 records verdict `none`: its searches found no open tool or library that deduplicates issue filing by a class marker or suppresses a repeat comment. The project builds a small internal change instead. Cost: about 15,000 tokens to build, 5,000 tokens to keep and fix, and 1 hour elapsed. Internal code deleted: none; the revert signal and `raise_incident_alarm` are extended.
