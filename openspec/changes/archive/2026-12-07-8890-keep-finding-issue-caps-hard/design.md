# Design

## Decisions
- Remove the completed-since-last-run bonus in `effective_new_issue_cap`, computing `min(issue_limit, max(0, weekly_issue_limit - weekly_created))` directly.
- Define `DEFAULT_ROADMAP_FINDING_ISSUES_ISSUE_LIMIT = 3`, `DEFAULT_ROADMAP_FINDING_ISSUES_WEEKLY_ISSUE_LIMIT = 10`, and `DEFAULT_ROADMAP_FINDING_ISSUES_FINDINGS_LIMIT = 20` in `src/devops_cli/config/defaults.py`.
- Add `RoadmapFindingIssuesConfig` mounted at `roadmap.finding_issues` in `src/devops_cli/config/settings.py` with fields `issue_limit`, `weekly_issue_limit`, and `findings_limit`, each constrained by `ge=1` and `le=CONST_ROADMAP_LIMIT_CEILING_FACTOR * default`.
- Thread optional `issue_limit`, `weekly_issue_limit`, and `findings_limit` overrides through `FindingIssueGroup.split_findings`, `effective_new_issue_cap`, and `plan_finding_issues`, defaulting to `load_settings().roadmap.finding_issues` when omitted so existing callers and test doubles keep working without extra ceremony.
- Keep `CONST_ROADMAP_FINDING_ISSUE_WEEKLY_DAYS` (7) and `CONST_ROADMAP_FINDING_ISSUE_CLOSE_WINDOW_DAYS` (30) as constants with class `kept`, and move the 3 deleted cap constants to `REMOVED` in `tests/roadmap/test_roadmap_limit_classes.py`.

## Rejected alternatives
- Amending ADR 0048 to retain a progress extension on new finding issues: ADR 0048 forbids progress extensions on new-issue caps to prevent intake floods.
- Duplicating the caps under both `roadmap.docs_audit` and `roadmap.pages_health`: the weekly cap counts all finding issues in a repository across all jobs, so two separate settings would conflict.
