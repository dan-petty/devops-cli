## MODIFIED Requirements

### Requirement: Per-repository filing and finding caps
The module SHALL read hard per-repository caps from `roadmap.finding_issues` (`issue_limit` default 3, `weekly_issue_limit` default 10, `findings_limit` default 20), SHALL file at most `min(issue_limit, max(0, weekly_issue_limit - created_last_7_days))` new issues per run with no bonus for completed issues, and SHALL include at most `findings_limit` findings per issue, ordering new groups worst-first (`pages_faults`, `links`, `missing_functionality`, `stale_docs`, `lint`, `style`).

#### Scenario: Caps leave overflow groups and findings in the plan
- **WHEN** a run sees 0 finding issues created in the last 7 days, 1 job finding issue older than 7 days closed as completed after `last_run`, 10 new groups, or a group with 25 findings
- **THEN** the run cap stays `issue_limit` (3 by default, never receiving a bonus), each issue carries at most `findings_limit` (20 by default) findings, and overflow groups and findings stay in the plan
