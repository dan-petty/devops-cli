# Study: Service mentions and pull request reviews

This study answers how the GitHub App `devops-cli-service` receives a mention in a comment and reviews a pull request (#6771, related to #6519). The Service acts from the cluster with the App key that it already holds, and no repository holds a key of the Service App. This page records the analysis and recommendations only; it makes no product change until the owner approves each part.

## 1. Webhook events and job lanes

The webhook router in `src/devops_cli/server/routes/webhooks.py:407` ([ADR 0009](../adr/0009-one-webhook-router-delivers-each-event-to-the-consumers-subscribed-to-it.md)) subscribes `roadmap_consumer` to `CONST_ROADMAP_WEBHOOK_EVENTS` (`src/devops_cli/config/constants.py:4299`):

- **`issues`, `push`**: intake and brain updates (`CONST_ROADMAP_INTAKE_BATCH_KEYS`, `SCOPED_UPDATES` in `src/devops_cli/roadmap/run.py:1555`).
- **`pull_request`, `pull_request_review`, `check_suite`**: `CONST_ROADMAP_WATCH_WEBHOOK_EVENTS` (`src/devops_cli/config/constants.py:4286`) routes pull request changes, submitted reviews, and completed check suites to the watch lane.
- **`issue_comment`**: `CONST_ROADMAP_COMMENT_WEBHOOK_EVENTS` (`src/devops_cli/config/constants.py:4292`) takes only `created` comments on issues. `_refuses_comment` (`src/devops_cli/server/routes/webhooks.py:123`) drops edits, bot senders, and pull request comments (`payload.issue.pull_request is not None`).
- **`release`**: `CONST_ROADMAP_RELEASE_WEBHOOK_EVENTS` (`src/devops_cli/config/constants.py:4296`) handles published releases.
- **Not subscribed today**: `pull_request_review_comment`. A GitHub App cannot read user notifications because the notification endpoints accept only a personal access token (classic) ([GitHub Notifications REST API](https://docs.github.com/en/rest/activity/notifications)), so the Service detects mentions strictly from webhook payloads.

**Recommendation:** Keep the existing `pull_request`, `pull_request_review`, and `check_suite` subscriptions in the watch lane, add `pull_request_review_comment` (`action == "created"`) to `CONST_ROADMAP_COMMENT_WEBHOOK_EVENTS`, and extend `_refuses_comment` to admit `issue_comment` (`created`) on pull requests only when the body matches a closed mention command. Route accepted mentions and review triggers into the existing per-repository job lanes of #6519 ([ADR 0021](../adr/0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md)) through `SCOPED_UPDATES` (`src/devops_cli/roadmap/run.py:1555`) so every trigger inherits lane serialization and metrics.

## 2. Trusted actors, bot filters, and duplicate deliveries

The trust boundary starts from `src/devops_cli/roadmap/trust.py:62` and `src/devops_cli/server/routes/webhooks.py:134`:

- **Author association**: `_comment_refusal` (`src/devops_cli/server/routes/webhooks.py:134`) accepts a comment only when `comment.author_association` is in `CONST_ROADMAP_TRUSTED_AUTHORS` (`OWNER`, `MEMBER`, `COLLABORATOR`), matching `is_trusted` (`src/devops_cli/roadmap/trust.py:75`). Because GitHub sets `author_association` on every webhook payload, no static username allowlist can drift.
- **Bot and own-account filters**: `_refuses_comment` (`src/devops_cli/server/routes/webhooks.py:123`) drops every sender whose login ends with `[bot]`, and `_own_write_refusal` (`src/devops_cli/server/routes/webhooks.py:376`) drops deliveries from `service_manager.bot_login` (`ignored_own_write`). No bot account can trigger a mention command, which prevents reply loops.
- **Repeated deliveries**: the webhook router deduplicates `X-GitHub-Delivery` IDs in memory (`DeliveryLRUCache` in `src/devops_cli/server/routes/webhooks.py`), which stops retries within one pod lifetime. Across pod restarts or manual webhook redeliveries, Valkey shared state ([ADR 0021](../adr/0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md)) should also record handled `comment.id` values with a bounded TTL so one comment never triggers two jobs.

**Recommendation:** Require `author_association` in `CONST_ROADMAP_TRUSTED_AUTHORS` and non-bot `sender.login` for every mention, keep `_own_write_refusal`, and add a Valkey-backed `comment.id` deduplication key beside `DeliveryLRUCache`.

## 3. Allowed mention commands and cost limits

Today `implement: retry` is a closed command (`src/devops_cli/roadmap/stop_clear.py:7`) that clears an `implement.stopped` block only when posted by a trusted author after the stop comment. Free-form mention prose is unsafe even from trusted accounts because quoted text from third parties can appear inside a thread.

A closed mention command table keeps every action deterministic:

- **Retry a stopped item**: `implement: retry` (existing behavior in `src/devops_cli/roadmap/stop_clear.py:7`).
- **Re-run an eligible roadmap step**: `@devops-cli-service refine`, `@devops-cli-service resolve`, or `@devops-cli-service explain`, subject to the same `status/*` and `owner/*` guards that `due_jobs` enforces (refusing claimed `owner/agent` or `owner/human` items).
- **Request a pull request review**: `@devops-cli-service review` on an open pull request, queueing one bounded review pass.
- **Cost and rate limits**: deduplicate strictly to one run per `comment.id`, enforce a per-item cooldown (for example 10 minutes between mention triggers on the same issue or pull request), apply the existing per-job token and round caps (`roadmap.review.token_budget`, `roadmap.review.rounds` in `src/devops_cli/roadmap/steps/review.py:31`), and count all model spend against the daily gateway tag budget ([the model budget page](model-budget.md)).

**Recommendation:** Parse mentions against a strict closed command table (exact command prefix on its own line, ignoring quoted lines starting with `>`), reject all free-form prompts, and bound each item with comment-ID deduplication, a per-item cooldown, and existing job token budgets.

## 4. Pull request reviews and release approval

Current behavior:

- GitHub review requests accept only user logins (`reviewers`) and teams (`team_reviewers`), not GitHub Apps ([GitHub Review Requests REST API](https://docs.github.com/en/rest/pulls/review-requests#request-reviewers-for-a-pull-request)). An App submits reviews directly with the `Pull requests` write permission ([GitHub App Permissions](https://docs.github.com/en/rest/authentication/permissions-required-for-github-apps)) via `POST /repos/{owner}/{repo}/pulls/{pull_number}/reviews`, specifying `event` (`APPROVE`, `REQUEST_CHANGES`, or `COMMENT`) and `commit_id` ([GitHub Pull Request Reviews REST API](https://docs.github.com/en/rest/pulls/reviews#create-a-review-for-a-pull-request)).
- The roadmap `review` step (`src/devops_cli/roadmap/steps/review.py:1`) already posts one `COMMENT` review on open bot pull requests with its verdict, reason, and evidence, and never approves (#5521).
- Release pull requests currently merge with 0 approving reviews required in the repository rulesets (`.github/workflows/release-merge.yml:65`, [ADR 0050](../adr/0050-release-please-drafts-and-auto-merges-releases.md)). `release-merge.yml` runs `devops_cli.release.merge_candidate` static guards and arms auto-merge with `--auto --squash --match-head-commit "$HEAD_SHA"` via the Release App token. In `dan-petty/github-workflows`, the reusable `release.yml` workflow also arms auto-merge and requests a review from its `reviewers` input.

Design for Service reviews by trigger and event:

- **Bot pull requests (automatic watch trigger or `@devops-cli-service review`)**: post `COMMENT` pinned to `commit_id` with verdict, reason, and evidence (unchanged from `src/devops_cli/roadmap/steps/review.py:1`). Never post `APPROVE` on non-release pull requests, because a person merges non-release pull requests (gate G2 in [the roadmap workflow](../ROADMAP_WORKFLOW.md)).
- **Blocking policy failures (explicit mention or deterministic rule)**: post `REQUEST_CHANGES` pinned to `commit_id` only when a deterministic rule fails on an automated pull request that waits for Service remediation.
- **Release pull requests (owner decision of 2026-11-22)**: trigger on `check_suite` (`completed`) and `pull_request` (`synchronize`) for open release pull requests that pass the `merge_candidate` static guards and hold no `hold-release` label. Verify that every check run on the head commit SHA completed with a passing conclusion, then submit an `APPROVE` review with `commit_id` set to that exact head SHA so any later push invalidates the approval.

Control analysis and owner review requests:

- **Does an `APPROVE` review add a control beyond required checks and auto-merge?** With rulesets requiring 0 approving reviews, `release-merge.yml` already prevents unguarded or stale merges via `merge_candidate`, `--match-head-commit`, and branch-protection required checks (`.github/workflows/release-merge.yml:78`). In that configuration, `APPROVE` adds a visible, SHA-pinned audit record in the pull request timeline but no additional merge block. It becomes an active merge control only if a repository ruleset raises `required_approving_review_count` to 1, allowing the Service App to satisfy the gate for passing release PRs while still blocking unreviewed human PRs.
- **Can the review request to the owner stop?** Yes. Because release pull requests already merge automatically under `release-merge.yml` and `hold-release` provides the explicit hold control (`.github/workflows/release-merge.yml:9`), requesting a review from the owner adds notification noise without acting as a merge gate.

**Recommendation:** Keep `COMMENT` reviews for bot pull requests, stop requesting owner reviews on automated release pull requests, and defer building Service `APPROVE` on release pull requests unless rulesets raise required approvals from 0 to 1 (in which case submit `APPROVE` with `commit_id` from the cluster Service only after all check runs on that SHA pass).

## Threat of untrusted comment text and controls

This repository is public, so any GitHub user can post comments on issues and pull requests (`AGENTS.md` rule 10). Treating comment text as an instruction creates prompt-injection, unauthorized job execution, reply-loop, and spend-exhaustion threats (`src/devops_cli/server/routes/webhooks.py:123`, `src/devops_cli/roadmap/trust.py:1`).

| Threat | Control | Enforcement source |
| :--- | :--- | :--- |
| Untrusted user triggers a job or injects prompt text | Accept mentions only when `author_association` is in `CONST_ROADMAP_TRUSTED_AUTHORS` (`OWNER`, `MEMBER`, `COLLABORATOR`) | `src/devops_cli/server/routes/webhooks.py:142`, `src/devops_cli/roadmap/trust.py:75` |
| Bot-to-bot or self-reply loop | Drop all senders ending with `[bot]` and drop `service_manager.bot_login` (`ignored_own_write`) | `src/devops_cli/server/routes/webhooks.py:129`, `src/devops_cli/server/routes/webhooks.py:376` |
| Duplicate or redelivered webhook replays a job | Deduplicate `X-GitHub-Delivery` in `DeliveryLRUCache` and persist processed `comment.id` keys in Valkey | `src/devops_cli/server/routes/webhooks.py`, [ADR 0021](../adr/0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md) |
| Prompt injection via free-form prose or quoted third-party text | Match only a closed command table on unquoted lines; ignore all free-form text | `src/devops_cli/roadmap/stop_clear.py:7` |
| Token or compute exhaustion from repeated mentions | Enforce per-item cooldown, per-job token/round caps, and daily gateway tag budgets | `src/devops_cli/roadmap/steps/review.py:31`, [model budget](model-budget.md) |
| Stale approval applied to a newer commit | Pin `commit_id` to the exact head SHA whose check runs all passed | [GitHub Pull Request Reviews REST API](https://docs.github.com/en/rest/pulls/reviews#create-a-review-for-a-pull-request) |

## 5. Open tool comparison and recommendation

| Tool | License | Last release (checked 2026-12-11) | Covers | Lacks or drawbacks |
| :--- | :--- | :--- | :--- | :--- |
| [`anthropics/claude-code-action`](https://github.com/anthropics/claude-code-action) | `MIT` | `v1` (2025-08-26; repository pushed 2026-12-10) | `@mention` triggers and pull request reviews inside GitHub Actions | Runs in repository workflows without the cluster Service App key or Valkey shared state; designed around free-form prompt execution in CI |
| [`probot/probot`](https://github.com/probot/probot) | `ISC` | `v14.3.7` (2026-11-03; repository pushed 2026-12-10) | Event-driven GitHub App webhook routing in Node.js and TypeScript | Introduces a second runtime (Node.js), a separate cluster deployment, and duplicated App credentials outside the Python FastAPI Service |
| Service `WebhookConsumer` (`src/devops_cli/server/routes/webhooks.py:163`, [ADR 0009](../adr/0009-one-webhook-router-delivers-each-event-to-the-consumers-subscribed-to-it.md)) | `MIT` (in-repository) | `0.329.0` (in-repository) | Reuses HMAC verification, `DeliveryLRUCache`, `CONST_ROADMAP_TRUSTED_AUTHORS`, cluster App key, Valkey state, and job lanes | Needs small Python additions for `pull_request_review_comment`, closed mention parsing, and optional review-submit calls |

**Recommendation:** Implement accepted mention and review features inside the existing Service `WebhookConsumer` and `SCOPED_UPDATES` router (`src/devops_cli/server/routes/webhooks.py:407`, `src/devops_cli/roadmap/run.py:1555`, [ADR 0009](../adr/0009-one-webhook-router-delivers-each-event-to-the-consumers-subscribed-to-it.md), [ADR 0021](../adr/0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md)). This satisfies the owner constraint that no repository holds a Service App key and reuses all existing security and lane controls without introducing a second runtime.

## Candidate follow-up issues

After the owner accepts or refuses each recommendation on #6771, file one issue per accepted part with `devops roadmap intake`:

1. **Closed mention commands on issues and pull requests**: subscribe `pull_request_review_comment` (`created`), admit pull request `issue_comment` mentions matching a closed command table, enforce `CONST_ROADMAP_TRUSTED_AUTHORS` plus bot/self filters, and deduplicate `comment.id` in Valkey.
2. **Stop owner review requests on automated release pull requests**: remove the owner review request from the release workflow once auto-merge and `hold-release` cover the workflow.
3. **Optional release pull request `APPROVE` with `commit_id`** (only if repository rulesets raise required approving reviews above 0): verify all head check runs passed and submit `APPROVE` pinned to `commit_id` from the cluster Service.
