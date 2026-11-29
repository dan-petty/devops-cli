# Study: Service mentions and pull request reviews

This study answers how the GitHub App `devops-cli-service` receives a mention in a comment and reviews a pull request, including automated approval of release pull requests (#6771, related to #6519 and #6770). It is a design study only and makes no product change until the owner approves the recommendation.

## 1. Webhook events and job lanes

Today the webhook router in `src/devops_cli/server/routes/webhooks.py` ([ADR 0009](../adr/0009-one-webhook-router-delivers-each-event-to-the-consumers-subscribed-to-it.md)) subscribes `roadmap_consumer` to `CONST_ROADMAP_WEBHOOK_EVENTS` (`src/devops_cli/config/constants.py`):

- **`issues`**: `CONST_ROADMAP_INTAKE_BATCH_KEYS` registers `opened` and `reopened` for intake, and `SCOPED_UPDATES` (`src/devops_cli/roadmap/run.py`) runs `_SCOPED_INTAKE` for `opened`, `edited`, and `reopened`.
- **`pull_request`, `pull_request_review`, `check_suite`**: `CONST_ROADMAP_WATCH_WEBHOOK_EVENTS` routes `pull_request` (`opened`, `reopened`, `synchronize`, `closed`, `labeled`, `unlabeled`, `ready_for_review`), `pull_request_review` (`submitted`), and `check_suite` (`completed`) to `_SCOPED_WATCH`.
- **`issue_comment`**: `CONST_ROADMAP_COMMENT_WEBHOOK_EVENTS` includes `issue_comment`, but `_refuses_comment` (`src/devops_cli/server/routes/webhooks.py`) accepts only `created` comments on issues and drops comments on pull requests (`payload.issue.pull_request is not None`).
- **`release`**: `CONST_ROADMAP_RELEASE_WEBHOOK_EVENTS` handles `published` releases via `_SCOPED_RELEASE`.

To handle mentions and pull request reviews in the `#6519` job lanes (`src/devops_cli/models/webhooks.py`, `tests/server/routes/test_roadmap_consumer_comment_events.py`, `tests/server/routes/test_roadmap_consumer_pull_events.py`, [ADR 0021](../adr/0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md)):

1. Add `pull_request_review_comment` (`action == "created"`) to `CONST_ROADMAP_COMMENT_WEBHOOK_EVENTS` and allow `issue_comment` (`created`) on a pull request when its body matches an explicit Service mention command.
2. Keep `pull_request` (`opened`, `synchronize`), `pull_request_review` (`submitted`), and `check_suite` (`completed`) wired through `CONST_ROADMAP_WATCH_WEBHOOK_EVENTS` and add a dedicated review handler in `SCOPED_UPDATES` for release pull request checks and mention-triggered review passes.

## 2. Trusted actors, bot and self filters, and duplicate checks

Only an author with repository write access may start Service work from a mention or trigger a Service response (`src/devops_cli/roadmap/trust.py`, `src/devops_cli/server/routes/webhooks.py`):

- **Author association**: Accept only payloads whose `comment.author_association` (or sender/author association) is in `CONST_ROADMAP_TRUSTED_AUTHORS` (`OWNER`, `MEMBER`, `COLLABORATOR`), matching `_comment_refusal`. GitHub supplies `author_association` in every payload, so no static username allowlist can go stale.
- **Bot and own-account checks**: Drop every delivery where `sender.login` ends with `[bot]` (`_BOT_SUFFIX` in `_refuses_comment`), and drop every write by `service_manager.bot_login` in `_own_write_refusal` (`ignored_own_write`). This stops infinite reply loops.
- **Repeated delivery and comment checks**: `DeliveryLRUCache` (`src/devops_cli/server/routes/webhooks.py`) deduplicates `(delivery_id, consumer)` per `X-GitHub-Delivery` header in memory, and Valkey shared state ([ADR 0021](../adr/0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md)) should also record processed `comment.id` values (via `WebhookComment`) so pod restarts or webhook redeliveries never trigger a second job for the same comment.

## 3. Allowed mention commands and cost limits

A mention does not accept free-form instructions. Each accepted mention maps through a closed command table to at most one eligible job on that item ([CONTEXT.md](../../CONTEXT.md), [the roadmap workflow](../ROADMAP_WORKFLOW.md)):

- **Retry a stopped item**: `implement: retry` (`CONST_ROADMAP_IMPLEMENT_RETRY_COMMENT`, `src/devops_cli/config/constants.py`) clears an `implement.stopped` block when posted after the stop comment by a trusted author.
- **Re-run or answer an eligible roadmap step**: Closed subcommands such as `@devops-cli-service explain`, `@devops-cli-service refine`, or `@devops-cli-service resolve` enqueue only the job that the item's `status/*` and `owner/*` labels already allow (refusing claimed `owner/agent` or `owner/human` items and untouched blocked gates).
- **Pull request review request**: `@devops-cli-service review` enqueues one read-only review pass on an open pull request.
- **Cost and rate bounds**: Deduped to one run per accepted comment id and delivery id, gated by `owner/*` and `status/*` state, bounded by the Service's GitHub request budget and per-job spend caps ([ADR 0021](../adr/0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md), [ADR 0044](../adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md)).

## 4. Pull request reviews and release approvals

GitHub does not allow requesting a review from a GitHub App bot directly (`devops-cli-service[bot]`), so #6770 requests review from `dan-petty` in workflows while the cluster Service performs automated release pull request approval using the App credentials it already holds ([CONTEXT.md](../../CONTEXT.md), `src/devops_cli/models/webhooks.py`):

- **Triggers**: Handle `check_suite` with `action == "completed"` and `pull_request` with `action == "synchronize"` (plus `opened` and `ready_for_review` for initial state tracking).
- **Head commit verification**: Read the current pull request head SHA (`pull_request.head.sha`) and list the check runs of that exact head commit. Act only when all required/completed check runs of that head commit pass, preventing stale approvals from an older commit.
- **Review events and `commit_id`**: Submit a pull request review through the GitHub Pull Request Reviews REST API (`src/devops_cli/github/client.py`, `src/devops_cli/github/pr_monitor.py`) with `commit_id` pinned to the checked head SHA:
  - `APPROVE` with `commit_id` when every check run of an eligible release pull request head commit passes.
  - `REQUEST_CHANGES` with `commit_id` when a deterministic policy check or review gate finds blocking defects.
  - `COMMENT` with `commit_id` when posting non-blocking diagnostics or answer summaries.

Running approval inside the cluster Service avoids placing the Service App private key or installation tokens inside per-repository GitHub Actions workflows (#6770).

## Threat of untrusted comment text and controls

GitHub issues and pull requests in public repositories allow comments from arbitrary accounts (`AGENTS.md` rule 10). Treating comment text as an instruction creates prompt-injection, unauthorized job execution, and token-exhaustion risks (`src/devops_cli/server/routes/webhooks.py`, [the roadmap workflow](../ROADMAP_WORKFLOW.md)):

| Control | Mechanism | Source |
| :--- | :--- | :--- |
| Author association check | Allow only `author_association` in `CONST_ROADMAP_TRUSTED_AUTHORS` (`OWNER`, `MEMBER`, `COLLABORATOR`) | `src/devops_cli/server/routes/webhooks.py` |
| Bot and own-account check | Drop `sender.login.endswith("[bot]")` (`[bot]`) and `service_manager.bot_login` (`ignored_own_write`) | `src/devops_cli/server/routes/webhooks.py` |
| Delivery ID and comment ID check | Deduplicate `X-GitHub-Delivery` in `DeliveryLRUCache` and processed comment IDs in shared state | `src/devops_cli/server/routes/webhooks.py` |
| Closed set of commands | Match only fixed tokens (precedent: `implement: retry`); drop all free-form prose | `src/devops_cli/config/constants.py` |

## 5. Tool comparison and recommendation

| Option | License and activity | Covers | Lacks or drawbacks |
| :--- | :--- | :--- | :--- |
| `anthropics/claude-code-action` (`https://github.com/anthropics/claude-code-action`) | `MIT`, pushed `2026-11-25` | `@mention` triggers and pull request reviews in GitHub Actions | Runs in repository workflows without the cluster App key or Valkey shared state; encourages free-form prompt execution from workflows |
| `probot/probot` (`https://github.com/probot/probot`) | `ISC`, pushed `2026-11-25` | Event-driven GitHub App framework in Node.js and TypeScript | Adds a second GitHub App credential, Node runtime, and cluster deployment outside the Python FastAPI Service |
| `WebhookConsumer` in the Service router (`src/devops_cli/server/routes/webhooks.py`) | In-repository Python FastAPI consumer ([ADR 0009](../adr/0009-one-webhook-router-delivers-each-event-to-the-consumers-subscribed-to-it.md), [ADR 0021](../adr/0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md), [CLUSTER.md](../CLUSTER.md)) | Reuses HMAC verification, payload validation, `DeliveryLRUCache`, `CONST_ROADMAP_WEBHOOK_EVENTS`, cluster App key, and lane metrics | Requires adding mention parsing, `pull_request_review_comment`, and review-submit client calls in Python |

**Recommendation:** Build mentions and pull request reviews as consumers/handlers on the existing `WebhookConsumer` and `SCOPED_UPDATES` router in `src/devops_cli/server/routes/webhooks.py` and `src/devops_cli/roadmap/run.py` ([ADR 0009](../adr/0009-one-webhook-router-delivers-each-event-to-the-consumers-subscribed-to-it.md), [ADR 0021](../adr/0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md)). This keeps the App private key in one cluster workload, preserves existing security controls, and integrates directly with #6519 job lanes.

## Follow-up parts

Each build step after owner approval of this study maps to one candidate issue:

- `feat(service): route trusted comment mentions to closed commands` — subscribe to `pull_request_review_comment` created, admit pull request `issue_comment` mentions with a closed command table, and enforce `CONST_ROADMAP_TRUSTED_AUTHORS` plus bot/self checks.
- `feat(service): record handled comment IDs across webhook restarts` — store processed webhook comment IDs alongside `DeliveryLRUCache` in shared Valkey state.
- `feat(github): add pull request review submit method with commit_id` — add a typed method on `GitHubClient` (`src/devops_cli/github/client.py`) for `POST /repos/{owner}/{repo}/pulls/{pull_number}/reviews` accepting `COMMENT`, `APPROVE`, or `REQUEST_CHANGES` and pinning `commit_id`.
- `feat(service): approve release pull requests on passing check_suite` — trigger on `check_suite` completed and `pull_request` synchronize, verify every head commit check run passed, and submit `APPROVE` with `commit_id`.
