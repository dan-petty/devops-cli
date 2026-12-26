# Tasks

## 1. Stop repeat and closed-revert incident issues

Kind: behavior. Reads: `src/devops_cli/roadmap/incident.py`, `src/devops_cli/github/client.py`, `tests/roadmap/test_roadmap_incident.py`. Changes: `tests/roadmap/test_roadmap_incident.py`, `src/devops_cli/roadmap/incident.py`.

- [ ] 1.1 Write the failing tests first in `tests/roadmap/test_roadmap_incident.py` with the existing `web: WebFake` fixture and `_setup_github_base`, `_setup_alertmanager`, `_alert`, `_created_issues` and `_posted_comments`. Add a closed-revert test: a revert commit `deadbeef1234` and a search hit with `state="closed"`, a body holding `<!-- devops-incident-class: revert:deadbee -->`, and `assignees=[]`; run `run_incident_job` in mode `on` and assert `_created_issues(web) == []` and `result.opened == []`. Add an open-revert test: a dynamic `opened_store` list as `search_items`, a `POST /repos/{_REPO}/issues` handler that appends the created open issue, and a `POST /repos/{_REPO}/issues/<number>/comments` handler; run `run_incident_job` two times with the same revert commit and assert the first run opens one issue, the second run opens none and comments none, `_posted_comments(web) == []`, and `len(_created_issues(web)) == 1`. Add a closed-SLO test: an SLO burn alert with `search_items` holding a closed issue with the class marker `slo-burn:slo-3` and assert the run makes one `create_issue` call and lists the new issue in `result.opened`. On the base, the closed-revert test files a new issue and the open-revert test posts a repeat comment.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py` (fails before 1.2, passes after)
- [ ] 1.2 Change `src/devops_cli/roadmap/incident.py`. Add `file_once: bool = False` to `IncidentSignal` and to `raise_incident_alarm`, and pass `file_once=signal.file_once` from `_publish_incident_signals`. Keep the result of `client.search_issue_bodies(repo, search_marker)` in a local variable and add a module-level helper that returns the oldest hit of any state whose body holds `marker`. After the existing open-issue and `earlier` lookups, when no open issue is held and `file_once` is true, return `Alarm(repo=repo, number=hit.number, filed=False, commented=False, body=hit.body or "")` for that hit without an assignee check, without calling `body()`, and without `client.create_issue`. Leave `_open_alarm`, the search read, and the default `file_once=False` unchanged. In `evaluate_revert_commit_triggers`, set `file_once=True` and `post_repeat_comment=False` on the revert signal. Keep the class key `revert:<short_sha>` and the 20-commit scan unchanged. Put the any-state lookup in a helper so the function stays under the complexity and nesting caps in `CONTRIBUTING.md` Quality limits, and update the `raise_incident_alarm` docstring to name the `file_once` rule.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/incident.py tests/roadmap/test_roadmap_incident.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/incident.py`

## 2. Run the incident checks

Kind: other. Reads: `tests/commands/test_roadmap_step_incident.py`, `tests/commands/test_roadmap_step_incident_issue_repo.py`, `openspec/changes/11765-a-closed-revert-incident-comes-back/.openspec.yaml`. Changes: none.

- [ ] 2.1 Run the incident tests together, including the command step tests.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py tests/roadmap/test_roadmap_incident_close_quiet.py tests/commands/test_roadmap_step_incident.py tests/commands/test_roadmap_step_incident_issue_repo.py`
- [ ] 2.2 Prove that the change folder validates in strict mode.
  - Verification: `$ uv run devops openspec validate 11765-a-closed-revert-incident-comes-back --strict`
- [ ] 2.3 Run the repository documentation check after the code change.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11765-a-closed-revert-incident-comes-back` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py -k revert` on the merged commit and post in one comment on #11765 that the revert tests pass and that a closed revert incident files no new issue while an open revert incident gets no repeat comment.
- Pending an agent: after the merge, read the incident class list with `grep -rhoE 'incident_class="[^"]+"' src/devops_cli/roadmap/incident.py | sort -u` and post in one comment on #11765 that the list still holds `revert_on_main` and the other non-revert classes.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
