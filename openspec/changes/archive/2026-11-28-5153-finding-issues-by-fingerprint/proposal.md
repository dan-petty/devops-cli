# Proposal: #5153 File, Update, and Close Finding Issues by Fingerprint

## Why
Recurring docs, Pages, and audit jobs that file an issue per finding run flood the repository when no helper deduplicates by content hash, updates bodies when findings change, or closes issues after clean runs.

## What Changes
- Add `CONST_ROADMAP_FINDING_ISSUE_MARKER` to `src/devops_cli/config/constants.py` and optional `created_at` / `closed_at` fields on `IssueSearchHit` in `src/devops_cli/github/client.py`.
- Add `src/devops_cli/roadmap/finding_issues.py` implementing fingerprint marker encoding/parsing, sorted worst-first grouping (`pages_faults`, `links`, `missing_functionality`, `stale_docs`, `lint`, `style`), 20-finding issue caps, 1-search reconciliation, 2-miss auto-close with commit comment, `not_planned` handling, 3 (+3 completed-since-last-run, max 10 per 7 days) caps, `intake_candidate` filing with `filed_by="agent"`, `--plan` reporting, and zero-request `--dry-run` request plans.
- Register `devops roadmap finding-issues` in `src/devops_cli/commands/roadmap_jobs.py` and `src/devops_cli/commands/roadmap.py`, with help/message text in `src/devops_cli/lang/en/`.

## Capabilities
### New Capabilities
- `roadmap-finding-issues`: Fingerprint-keyed filing, body updates, miss counting, auto-close, caps, plan mode, and dry-run planning for automated finding groups.

## Impact
- Adds the shared helper module, CLI command, help/message entries, regenerated CLI docs, and unit tests. Existing filers (`review`, `research`, `alert_filer`) remain untouched until follow-up wiring items.

## Feasibility
- Confirmed `GitHubClient` already provides `search_issue_bodies`, `update_issue_body`, `close_issue`, and `create_issue_comment`; `intake_candidate` accepts `NewCandidate(..., filed_by=Filer.AGENT)`.

## Existing Tool Considered
- Evaluated `reviewdog` and title-keyed GitHub Actions; neither maintains an HTML body fingerprint marker, updates on hash changes, closes after two clean runs, or enforces per-repo caps through `intake_candidate`.
