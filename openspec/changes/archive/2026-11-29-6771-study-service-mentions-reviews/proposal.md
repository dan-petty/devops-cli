# Proposal: #6771

## Why
The Service webhook router currently receives only `issues` intake triggers (`opened`, `reopened`), `pull_request` / `pull_request_review` / `check_suite` watch triggers, `issue_comment` on issues, and `release` events, while dropping pull request comments and carrying no mention parser or cluster-side review submission design (#6771).

## What Changes
- Write the design study `docs/roadmap/service-mentions-and-reviews.md` answering all five questions with repository sources, the threat controls for untrusted comment text, release pull request approval rules, tool comparison (`anthropics/claude-code-action`, `probot/probot`, and `WebhookConsumer`), and Conventional Commit titles for follow-up issues.
- Link `docs/roadmap/service-mentions-and-reviews.md` from `docs/ROADMAP_WORKFLOW.md` so it stays within two links of `AGENTS.md`.
- Add offline verification tests in `tests/docs/test_service_mentions_reviews_study.py`.

## Capabilities

### New Capabilities
- `service-mentions-and-reviews`: design study documenting webhook event subscriptions, trusted-actor and bot/self/dedup controls, closed mention command bounds, release pull request `APPROVE` with `commit_id`, and follow-up issue titles.

## Impact
- `docs/roadmap/service-mentions-and-reviews.md`
- `docs/ROADMAP_WORKFLOW.md`
- `tests/docs/test_service_mentions_reviews_study.py`

## Feasibility
Confirmed against `src/devops_cli/server/routes/webhooks.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/models/webhooks.py`, `src/devops_cli/roadmap/run.py`, `src/devops_cli/github/client.py`, `src/devops_cli/github/pr_monitor.py`, `.nav.yml` (covers `docs/roadmap/*.md`), and `tests/invariants/test_agents_md.py`. Docs-only study plus offline tests.

## Existing Tool Considered
Evaluated `anthropics/claude-code-action` (MIT, pushed 2026-11-25) and `probot/probot` (ISC, pushed 2026-11-25) against extending `WebhookConsumer` in `src/devops_cli/server/routes/webhooks.py`; recommending `WebhookConsumer` with zero product code changes in this PR.
