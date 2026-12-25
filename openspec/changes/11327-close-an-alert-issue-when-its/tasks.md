# Tasks

## 1. Behavior: the quiet query reads the class of the issue

- [ ] 1.1 Change `tests/roadmap/test_roadmap_incident_close_quiet.py` first. The new cases fail until task 1.2 is done.
  - Add `_body(class_key, labels)`, which writes the heading, the line `Labels: {labels}` and the class marker. Use the class key `warning:KubePodNotReady` for `BODY`, because the incident job writes no key `warning_alert:`.
  - Replace the parameter `firing` of `_series` with `*series`, the label sets that `ALERTS` had in 24 hours. The fake gives a series when one label set holds the value of each matcher in the query. A query with a missing matcher then reads too much, and a query with a wrong matcher reads nothing.
  - Query cases. Each one asserts that the step sends the `Watchdog` query and the expected full query, and no other query. The issue closes, and the comment holds the full query. The class keys are `warning:KubePodNotReady`, `warning:TargetDown:ns=web`, `warning:TargetDown:node=node-1`, `warning:TargetDown:ns=web:node=node-1`, `warning:TargetDown:node=metrics.example.com:8080`, `warning:TargetDown:ns=monitoring:node=https://grafana.example.com/`, `alert:NodeNotReady:node-1`, `ci-job-time:CI Quality Gate:gate:main` (a key can hold a space) and the two masked keys. Make the masked values with `mask_private_hosts`. One key has `ns=web` and the masked text of `localhost:8443` as the node. The other key has the masked text of `localhost` as the namespace and `node=node-1`.
  - Series cases. An issue closes when its alert has only `pending` series. An issue of namespace `object-store` closes when the alert fires only in namespace `other`, and stays open when it fires in `object-store`. An issue with a masked node stays open when the alert fires in its namespace.
  - Unsafe cases. Each one asserts that the `Watchdog` query is the only query, and that the step closes nothing and writes no comment. Use a double quote, a backslash and a space in the alert name, in the namespace and in the node, and the class key `warning:Alert` with labels that have no `alertname`.
  - Keep the present cases of the reopen, the pull request, the closed issue, the missing marker and the close-after marker.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident_close_quiet.py`
- [ ] 1.2 Build the query from the class.
  - Add `CONST_MASKED_HOST` with the value `<masked-host>` to `src/devops_cli/config/constants.py`, and use it in `mask_private_hosts` (`src/devops_cli/security/sanitizer.py:450`).
  - In `src/devops_cli/roadmap/incident.py`, add the pattern of D1 and a helper beside `_QUIET_WINDOW` (`:1188`). The helper takes the body and the alert name, and gives the query of D3 or None. It gives None when the alert name fails the present check or the body has no class key. It also gives None when a key that starts with `warning:` does not match D1.
  - In `close_quiet_alert_issues`, replace the check and the query of `:1246-1249` with the helper, and correct the docstring (`:1228-1235`). An issue with no query stays open.
  - In `incident_closed_quiet_alert` (`src/devops_cli/lang/en/messages.py:4214-4219`), replace the fixed query with `{query}`, and say that the alert did not fire for the class of this issue. Give the sent query to the message. Then run `uv run devops docs generate`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident_close_quiet.py tests/commands/test_roadmap_step_incident_issue_repo.py tests/security/test_private_host_masking.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/incident.py src/devops_cli/security/sanitizer.py`
  - Verification: `$ uv run devops docs check`

## 2. Documents: the rule of the quiet query

- [ ] 2.1 In `docs/ROADMAP_WORKFLOW.md:153`, replace the condition "when no series of the alert existed in the last 24 hours" of the incident step. Say that the quiet query counts only series with `alertstate="firing"`. Say that the query of a warning issue reads only the namespace and the node of its class. Say that a value with `<masked-host>` gives no matcher. Say that an unsafe value closes nothing. Keep the other conditions.
  - Verification: `$ git grep -q 'alertstate="firing"' docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ git grep -q '<masked-host>' docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change as the last commit of the pull request: `uv run devops openspec archive 11327-close-an-alert-issue-when-its`.
- Pending an agent: run `uv run devops gh issue list -R dan-petty/homelab --state open --search 'devops-incident-class in:body' --limit 100 --json number,body --jq '.[] | select(.body | startswith("### Incident Trigger (")) | .number, (.body | scan("Labels: .*|devops-incident-class: .*"))'` after the deploy of the release and the next run of the incident step. Run it again with `-R dan-petty/devops-cli`. The output gives the number, the labels and the class of each open alert issue. An issue whose labels have no `alertname` is not part of the check. Then run `uv run devops prometheus query '<query>'` for each class. For a class `warning:<name>:ns=<ns>:node=<node>`, the query is `max_over_time(ALERTS{alertname="<name>",alertstate="firing",namespace="<ns>",node="<node>"}[24h])`. Leave out the matcher of a part that the class does not have or that holds `<masked-host>`. For each other class, the query is `max_over_time(ALERTS{alertname="<name>",alertstate="firing"}[24h])` with the `alertname` of the labels. The check passes when the query of each open issue gives a series, or when the issue has a reason to stay open. The first reason is an open pull request that closes the issue with a closing keyword. The second is a reopen by a person less than 24 hours ago. The third is a close-after marker in the future. The last is an unsafe value in the class, but a port or a URL in the node is safe. An open issue with no series and no reason fails the check. This rule includes dan-petty/homelab#2193 and dan-petty/homelab#2200. Post one comment on #11327 with the number of open issues of each repository. For each open issue, give its number, the count of series and the reason. Write no node name and no address in the comment.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
