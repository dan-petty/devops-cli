## Why

Owner direction of 2026-11-22 requests a design study of how the GitHub App `devops-cli-service` receives comment mentions and reviews pull requests from the cluster without placing Service App keys in repositories (#6771).

## What Changes

- Add `docs/roadmap/service-mentions-and-reviews.md` answering the five study questions with verified sources and recommendations, plus the threat-and-controls table for untrusted comment text.
- Link `docs/roadmap/service-mentions-and-reviews.md` from `docs/ROADMAP_WORKFLOW.md`.

## Existing Tool Considered

Study document only (alternatives check: `not-applicable`, no code built, 0 tokens / 0 elapsed time for code). Compares `anthropics/claude-code-action`, `probot/probot`, and the existing Service `WebhookConsumer` (ADR 0009).

## Impact

- `docs/roadmap/service-mentions-and-reviews.md`
- `docs/ROADMAP_WORKFLOW.md`
