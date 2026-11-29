# Design

## Decisions
- Recommend implementing mentions and pull request reviews on the existing `WebhookConsumer` and `SCOPED_UPDATES` router (`src/devops_cli/server/routes/webhooks.py`, `src/devops_cli/roadmap/run.py`) so the Service App private key remains in one cluster workload under existing HMAC, `author_association`, bot/self, and delivery/comment ID controls.
- Pin release pull request `APPROVE`, `REQUEST_CHANGES`, and `COMMENT` reviews to the checked head commit SHA (`commit_id`) after verifying head `check_suite` / check runs pass.
- Enforce a closed command table for mentions (extending the `implement: retry` precedent) so untrusted comment prose never reaches models as instructions.

## Rejected alternatives
- `anthropics/claude-code-action`: runs in per-repository workflows without cluster App keys or shared Valkey lane state and invites free-form prompt steering.
- `probot/probot`: introduces a second GitHub App credential, Node.js stack, and separate cluster deployment outside the Python FastAPI Service.
