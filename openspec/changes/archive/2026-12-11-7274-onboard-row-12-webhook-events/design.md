## Context

PR #7694 (#4417) replaced per-repository hooks with one account-wide GitHub App webhook checked via `GET /app/hook/config`. That endpoint returns URL, content type, and secret status, but not subscribed events.

## Decisions

- **Read `GET /app` via `app_get_page`**: `GET /app` authenticated with the App JWT returns the `events` array.
  - Rejected `GET /app/hook/config`: does not contain `events`.
  - Rejected `GET /repos/{repo}/hooks`: per-repository hooks were removed by #4417.
- **Report missing events as `RowState.PERSON` with `webhook_events_step`**: GitHub's REST API does not modify App event subscriptions (`PATCH /app/hook/config` only sets URL, content type, secret, and `insecure_ssl`), so a person enables missing events on the App's `Permissions & events` page. No write is sent and no secret value appears in the step.
