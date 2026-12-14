# Design

## Context

See `proposal.md` for the defect and its evidence. Six facts of this tree shape the approach:

- The metrics token asks for `repository_hooks: read` in two places: `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS` (`src/devops_cli/config/constants.py:1745-1750`, with the comment "The deliveries of the hooks of each repository (#5017)." at `:1746`) and `ROW_TOKEN_PERMISSIONS[ServiceRow.METRICS]` (`src/devops_cli/github/app_installation.py:93-104`, the entry at `:102`). `_token_permissions` merges the first into the token of a process that names no repository (`app_installation.py:667-681`), and the row token of the metrics row carries the second (`app_installation.py:85-104`). `administration: read` stays in both, because the traffic reads need it. `src/devops_cli/config/constants.py:1730-1732` states the rule: a token carries only the permissions that the roadmap jobs use.
- No code reads a repository hook: `git grep -n '/hooks' -- src` finds 4 lines, and each is a write guard, a rate-limit URL or a sanitizer rule (`src/devops_cli/config/constants.py:3538`, `src/devops_cli/github/api_guard.py:103`, `src/devops_cli/config/defaults.py:1435`, `src/devops_cli/security/sanitizer.py:385`).
- The metrics row reads the App-wide list with the App JWT: `report_delivery_failures` (`src/devops_cli/github/hook_deliveries.py:165-171`) calls `_listing` (`:136-149`), which calls `_read_listing` (`:111-134`): `app/hook/deliveries?per_page=100` through `app_get_page` (`src/devops_cli/github/app_installation.py:385`, the JWT at `:398`), the `repository_id` of each delivery (`hook_deliveries.py:96-99`), at most `DEFAULT_SERVICE_HOOK_DELIVERY_MAX_PAGES` pages (10, `src/devops_cli/config/defaults.py:1010`) with a warning past the cap (`hook_deliveries.py:126-132`), and one held read for `DEFAULT_SERVICE_HOOK_DELIVERY_CACHE_MINUTES` (13, `defaults.py:1004`). `app_get_page` counts no request of `devops_cli_github_requests_total`.
- The route gives a default-branch `push` that edits a docs glob to `launch_docs_audit` (`src/devops_cli/server/routes/webhooks.py:273-292`, called at `:307`), and it is the only caller of that function. `CONST_ROADMAP_WEBHOOK_EVENTS` holds 7 events, `push` included (`src/devops_cli/config/constants.py:4564-4572`), and step 8 of `docs/CLUSTER.md:51` names 6 of them.
- The alert descriptions are pinned by the promtool case file: `tests/prometheus/test_k8s_monitoring_alerting.py:613` (`test_promtool_accepts_every_alert_rule`) runs `promtool test rules`, and the expected annotations of the two webhook alerts hold the rule text (`tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml:43`, `:67`, `:115`, `:132`). A description and its expected annotation change in one commit.
- The specs are `openspec/specs/roadmap-service-alerts/spec.md` (31 requirements) and `openspec/specs/github-app-identity/spec.md` (43 requirements), and the archive appends an ADDED requirement at the end of its file. No requirement of this change is modified by the active changes `9554-scope-the-incident-step-token-to` and `9743-keep-the-stage-job-out-of`.

## Goals / Non-Goals

**Goals:**

- The metrics token asks for `administration: read` and for no repository hook permission, and a test of both maps fails on the base.
- No line of `src/`, of `docs/CLUSTER.md`, of the rule file, of its case file or of the living specs of the two capabilities names a repository hook, the deliveries of the hooks or the read of the hooks.
- The runbook gives the read that the code sends at the merge: the App-wide list `GET /app/hook/deliveries` with the App JWT, the repository from `repository_id`, no detail read, and the page Advanced > Recent Deliveries for a person.
- Step 8 of the runbook names the 7 App events, `push` included, and says which delivery starts the docs-audit launch of #5159.
- ADR 0059 records the out-of-date fact in its `## Status History` section and keeps its body.

**Non-Goals:**

- No change of the delivery read: no cache, no page cap, no detail read and no request counter. Those belong to #4118, which is merged (`src/devops_cli/github/hook_deliveries.py:136-149`).
- No change of `openspec/specs/roadmap-service-webhooks/spec.md`: its requirement "App hook deliveries reader" holds the read and its requests, and #4118 changed it.
- No change of the body of ADR 0059, of ADR 0015, of a threshold, of an alert expression, of a dashboard, of a command, of an option or of a message.
- No change of the events that the Service subscribes to: the events of the App are a setting that only a person changes, and GitHub has no API for them.

## Decisions

1. **Remove the `repository_hooks` entry from both maps and keep `administration: read`.** `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS` becomes `{"administration": "read"}`, and the comment of the traffic entry stays: `# The traffic endpoints of each repository (#4757).` The comment `# The deliveries of the hooks of each repository (#5017).` goes with the entry that it describes. `ROW_TOKEN_PERMISSIONS[ServiceRow.METRICS]` loses `"repository_hooks": "read"` and keeps its other 7 entries. The token that a process mints then names no repository hook permission, so an installation that grants none answers no 422, and the set is the one that the Service uses (`src/devops_cli/config/constants.py:1730-1732`).

2. **Add one test of the two maps, first, in `tests/github/test_job_token_permissions.py`.** The file holds the tests of `ROW_TOKEN_PERMISSIONS`, and its last test asserts a whole row with a dict literal (`:108-117`, `test_docs_audit_row_permissions_hold_required_reads_and_issues_write_only`). The new test is `test_metrics_row_permissions_hold_administration_read_and_no_repository_hooks`, and it asserts that `dict(ROW_TOKEN_PERMISSIONS[ServiceRow.METRICS])` is `{"actions": "read", "administration": "read", "checks": "read", "contents": "read", "issues": "read", "metadata": "read", "pull_requests": "read"}` and that `dict(CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS)` is `{"administration": "read"}`. The probe line of `proposal.md` prints `False` for both assertions on the base, so the test fails before the change and passes after it.

3. **Correct the tests that name the permission in the same commit.** `tests/github/test_github_app_identity.py:62` loses `"repository_hooks": "read"` from `ROADMAP_PERMISSIONS`; the docstring at `:175` says that the token asks for neither `administration` nor a repository hook permission; the log line at `:246` drops `repository_hooks, `; the 422 message at `:272` drops `repository_hooks (read), `; and the assertion at `:306` becomes `"administration" in message`, whose expected value stays `False`. `tests/github/onboard/test_service_onboard.py:63` loses its `"repository_hooks": "read"` entry. `tests/github/test_service_app_grant.py` needs no change: it asserts `administration: read` (`:92`).

4. **The spec delta of `roadmap-service-alerts` removes the stale requirement and adds the requirement of the App list.** The requirement "The metrics row counts the failed deliveries of the hooks" names `status=failure`, one hook and one inactive hook in its scenarios, and no App list. A MODIFIED block cannot rename a scenario: a draft that renamed "Two hooks and an inactive hook" answered `openspec validate --strict` with `MODIFIED "The metrics row counts the failed deliveries of the hooks" omits scenario(s) the current spec still has` (measured on a scratch copy of `openspec/`). So the delta REMOVES that requirement with its Reason and Migration, and ADDS "The metrics row counts the failed App deliveries" with 5 scenarios that the tests of `tests/github/test_hook_deliveries.py` assert: `test_app_deliveries_filter_to_repository_and_ignore_repository_routes` (`:127`), `test_a_read_counts_across_pages_since_last_good_read` (`:174`), `test_a_failed_read_keeps_last_good_timestamp_and_untrusted_origin_raises` (`:192`) and the page cap case at `:218-223`. The ADDED requirement names no request count and no detail read: the requirement "App hook deliveries reader" of `roadmap-service-webhooks` holds them.

5. **The other three requirements of `roadmap-service-alerts` keep their names and their scenarios, and change only the text that names the hooks.** "The gauge of failed deliveries follows the last read" changes the WHEN of "A refused read" to `GitHub refuses the read of the App deliveries`. "Failed deliveries of the hooks warn" is RENAMED to "Failed App deliveries warn", with a MODIFIED block under the new header that holds its description and its 3 scenarios unchanged. "The installation token reads the hooks" is REMOVED, because the token asks for no repository hook permission, and its Migration names the scenarios of `github-app-identity` that state the request. Archive applies RENAMED before MODIFIED, and the archived spec holds `Failed App deliveries warn` with the same 3 scenarios: measured on a scratch copy of `openspec/` with `openspec archive` and then `openspec validate --specs --strict`, which passes 537 specs.

6. **The delta of `github-app-identity` modifies 3 requirements and keeps each header and each scenario name.** The request body of "The token request names the roadmap jobs' permissions" loses `"repository_hooks": "read", ` and ends with `"administration": "read"`. The runner Job body ends with the words "with no `administration`". The log record of "GitHub's reply grants one more permission" ends `actions, administration, checks, contents, issues, metadata, pages, pull_requests, workflows`. The 422 message of "The installation does not grant a permission that the token asks for" loses `repository_hooks (read), `. The message of "The installation does not include the repository of a runner Job" ends with the words "holds no `administration`". After the archive, `grep -nE 'repository_hooks'` finds no line in either spec.

7. **`docs/CLUSTER.md` gives the App webhook in 10 lines.** The quoted text is the final text, and each line keeps the inline code of the document:

   - Step 1, line 44: the permission list loses `Webhooks read (the metrics row reads the deliveries of the hooks, #5017), `, so it reads "... Workflows read and write, Administration read (the `metrics` row reads the repository traffic, #4757), Pages read (...)". The sentence of the runner Job becomes:

     > The token of a runner Job does not ask for Administration read, because no step reads the traffic (#5058).

   - Step 8, line 51: the event list becomes "the events `issues`, `issue_comment`, `pull_request`, `pull_request_review`, `check_suite`, `release` and `push`", the count sentence becomes `The roadmap consumer takes these seven events, and a test checks them (#5035).`, and one sentence follows it:

     > A `push` to the default branch that edits a path of the docs globs starts the docs-audit launch of #5159, and no other delivery does (#8652).

   - Step 12, line 55: the entry of the metric becomes `devops_cli_service_webhook_delivery_failures` (the App webhook deliveries of a repository that got no 2xx answer since the last read of the metrics row, and at least in the last 15 minutes, by `repo` and `code`, as GitHub records them; the metrics row sets it; #5017, #6012). The App-wide list read, the `repository_id` sentence and the sentence `The request counter does not count these list reads.` stay as #4118 wrote them.
   - Item 23, line 70:

     > The `metrics` row counts the failed App webhook deliveries since its last good read, so a slower row does not lose one.

   - The paragraph of the Webhook route, line 141: the Cloudflare sentences stay, and the rest of the paragraph becomes:

     > GitHub records the answer of each delivery, and the page Advanced > Recent Deliveries of the App settings gives the request and the answer of each one (step 8). Each time the metrics row runs (every `roadmap.metrics.interval_minutes`, 13 by default, when a trigger comes), it reads the App-wide delivery list `GET /app/hook/deliveries` with the App JWT, at most once in each interval for all repositories, and finds the repository of a delivery from its `repository_id`. It sends no request for the detail of a delivery, and the request counter does not count these list reads. It sets `devops_cli_service_webhook_delivery_failures` by `repo` and `code` to the deliveries that got no 2xx answer since its last good read, and at least in the last 15 minutes (#6012). It follows the `Link` of each page until a delivery is older than its start, at most 10 pages, and then logs a warning. The first read of a new pod counts the last 15 minutes. A failed read fails the metrics row, and the gauge keeps the value of its last read. `RoadmapServiceWebhookDeliveriesFailed` fires when more than 5 deliveries of one repository failed since the last read (Alerts) (#5017), and the row `redeliver` sends a failed App delivery again (#4560).

     The 2 `devops gh api .../hooks/...` commands of that line go, and the settings page gives the same read to a person.

   - The row `RoadmapServiceWebhooksRejected`, line 168: the first 3 cells stay, and the last cell becomes:

     > Check the last delivery on the page Advanced > Recent Deliveries of the App settings (step 8). A delivery whose last `code` is 401 has a secret that is not the one in `service.github_app.webhook_secret`: set the same secret in the App settings (step 9). If each delivery gets 200 or 202, the deliveries are forged: read them in the Service log (`kubectl -n devops logs deployment/roadmap-service \| grep rejected`), and the 429 answers of Traefik (Webhook route).

   - The row `RoadmapServiceWebhookDeliveriesFailed`, line 169: the second cell becomes:

     > GitHub records more than 5 App webhook deliveries of one repository with no 2xx answer since the last read of the metrics row, and at least in 15 minutes, as the metrics row reads them (#5017, #6012). The row `redeliver` sends a failed App delivery again (#4560). The summary and the description name the repository.

     The last cell keeps its Cloudflare, 401, 429, 502 and 503 sentences, and its first sentence becomes `Read the failed deliveries on the page Advanced > Recent Deliveries of the App settings (step 8).`
   - The row `RoadmapServiceSelfDeliveriesHigh`, line 186: the first 3 cells stay, and the last cell ends:

     > Remove that repository from the repository access of the App installation (Settings > Applications > Installed GitHub Apps > `devops-cli-service` > Configure) until the loop is broken: it stops the deliveries of that repository only, and the deliveries of the other repositories go on.

   - Rollout check 3, line 224, becomes:

     > A delivery gets to the Service. Open the page Advanced > Recent Deliveries of the App settings, which gives the request and the answer of each delivery, and press Redeliver on a delivery to send it again. An answer of 200 or 202 means that the Service took the delivery: `devops_cli_service_webhook_deliveries_total{job="roadmap-service"}` counts it under its event and its outcome, and a `ping` counts one `ignored` delivery. An answer of 401 means that the secret of the App webhook is not the one in `service.github_app.webhook_secret`: set the same secret in the App settings (step 9).

   - Stop switch step 5, line 240, becomes:

     > Clear the box Active of the webhook in the App settings (Settings > Developer settings > GitHub Apps > `devops-cli-service`). GitHub sends no delivery then, and `PATCH /app/hook/config` cannot do it: that endpoint sets only the URL, the content type, the secret and `insecure_ssl`.

8. **The 3 alert lines and their 4 expected annotations name the App deliveries.** In `k8s/devops/monitoring/prometheus-rules-values.yaml`:

   - The description of `RoadmapServiceWebhooksRejected` (`:366`) becomes:

     > The webhook route of the roadmap Service rejected more than 20 deliveries in 15 minutes: a secret of the App webhook that is not the one in service.github_app.webhook_secret, or forged deliveries. Check the last delivery on the page Advanced > Recent Deliveries of the App settings (docs/CLUSTER.md, Roadmap service).

   - The comment above the next rule (`:367-371`) starts `# GitHub's record of the App webhook deliveries (#5017).` and keeps its other sentences.
   - The description of `RoadmapServiceWebhookDeliveriesFailed` (`:379`) becomes:

     > More than 5 App webhook deliveries of {{ $labels.repo }} got no 2xx answer since the last read of the metrics row, as GitHub records them. The row `redeliver` sends a failed App delivery again. A 403 with the header Server: cloudflare comes from the Cloudflare edge, which RoadmapServiceWebhooksRejected cannot see. Read the failed deliveries on the page Advanced > Recent Deliveries of the App settings (docs/CLUSTER.md, Roadmap service).

   The expected annotations of the case file (`tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml:43`, `:67`, `:115`, `:132`) hold the same two texts, with `example/app` in place of the label template. The comment of the case in `tests/prometheus/test_k8s_monitoring_alerting.py:397` becomes `# GitHub's record of the failed App webhook deliveries, set by the metrics row (#5017).` The sentence `GitHub does not send a failed delivery again.` goes from both texts, because the row `redeliver` sends it again (`src/devops_cli/github/hook_redelivery.py:333`).

9. **The source comments and docstrings state the App deliveries, and each paragraph stays wrapped at 100 characters as `pyproject.toml:193` sets.** In `src/devops_cli/config/constants.py:2023` the first line of the comment becomes `# The App webhook deliveries of a repository that got no 2xx answer since the last read of the`, and its next line stays. In `src/devops_cli/roadmap/run.py` the docstring says `Then read the App webhook deliveries of the repository that got no 2xx answer` at `:1165` and `read of the deliveries and a missing clone fail the row (#4052)` at `:1169`. In `src/devops_cli/github/app_installation.py` the module docstring at `:13-14` says that the metrics row needs to read the App webhook deliveries and the traffic (#5017, #4757), and the docstring of `_token_permissions` (`:672-674`) says that the metrics row reads the App webhook deliveries and the traffic, and that no step of a runner Job reads them, so a step cannot read a delivery or the settings of the repository (#5058). In `src/devops_cli/config/defaults.py` the comment at `:1005` becomes `# The deliveries in one page of a read of the metrics row: the most GitHub gives.` and the comment at `:1007-1009` counts `# The most pages of deliveries that one read of the metrics row reads (#6012): 1000`, with the rest of its lines unchanged.

10. **ADR 0059 gains one line at the end of its `## Status History` section.** The line is `<date>: Fact out of date: the Service metrics set has no repository_hooks: read (#7038).`, where `<date>` is the date of the merge in `YYYY-MM-DD`, and it follows the form of the 4 lines that the section holds (`docs/adr/0059-github-app-token-sets-and-write-guards.md`). The body stays, and the `body-hash` of the front matter stays with it, because the hash leaves out the Status History (`src/devops_cli/docs/adr_records.py:3-8`).

11. **The change writes the spec deltas now, and the archive applies them as the last commit of the pull request.** On a scratch copy of `openspec/`, `openspec archive 7038-remove-the-repository-hook-text-and` reports `github-app-identity: ~ 3 modified` and `roadmap-service-alerts: + 1 added, ~ 1 modified, - 2 removed, → 1 renamed`, and `openspec validate --specs --strict` then passes 537 specs.

## Risks / Trade-offs

- **The App still grants `repository_hooks: read` until a person removes it.** → The grant is harmless: the token asks only for the permissions of the maps, and GitHub refuses a token that asks for a permission that the installation does not grant. A person removes the grant at the next visit to the page Permissions & events of the App, for another reason. No step of this change needs it.
- **`push` reaches the route only after a person subscribes it in the App settings.** → Step 8 of the runbook says so, and the check of the item runs at least 1 day and at most 29 days after that visit, within the 30-day retention of Prometheus (`readers.prometheus.retention`, `src/devops_cli/roadmap/project_review/catalog.yaml:41`). `RoadmapServiceWebhookEventMissing` names the `issues` event only, so a `push` that never arrives fires no alert.
- **Two active changes add a line to the `## Status History` section of ADR 0059.** → The section is a list, so the second pull request to merge rebases one added line, and no fact is lost.
- **A person reads a settings page where the runbook named a command.** → The page gives the request and the answer of each delivery, which the 2 removed commands read one at a time, and it needs no App JWT: `uv run devops gh api 'app/hook/deliveries?per_page=1'` answers HTTP 401 with the token of the `gh` login (triage finding of 2026-12-04 on this item).

## Rejected alternatives

- **Keep `repository_hooks: read` in the maps.** No code reads a repository hook (`git grep -n '/hooks' -- src` finds no read of `repos/<owner>/<repo>/hooks`), so the entry asks for a permission that the Service does not use, and `src/devops_cli/config/constants.py:1730-1732` says that a token carries only the permissions that the roadmap jobs use.
- **MODIFIED for "The metrics row counts the failed deliveries of the hooks", with the same scenario names.** Its scenario "Two hooks and an inactive hook" and the THEN of "A gap of hours" name one hook, which the App-wide list has no room for, and a MODIFIED block cannot rename a scenario: a draft that renamed one answered `MODIFIED "..." omits scenario(s) the current spec still has` from `openspec validate --strict`.
- **Turn off the App webhook with `PATCH /app/hook/config` in stop switch step 5.** That endpoint sets only `url`, `content_type`, `secret` and `insecure_ssl` (https://docs.github.com/en/rest/apps/webhooks#update-a-webhook-configuration-for-an-app), so it cannot turn the webhook off, and the step would fail at the moment a person stops the Service.
- **Clear the box Active of the App webhook in the row `RoadmapServiceSelfDeliveriesHigh`.** It stops the deliveries of all repositories, and the row names one repository whose bot writes in a loop (`docs/CLUSTER.md:186`). Removing that repository from the repository access of the installation stops its deliveries only.
- **A new command that signs an App JWT for the delivery reads.** The page Advanced > Recent Deliveries gives each delivery with its request and its answer, so the command would add code, a token source and a test for a read that a person already has. Written cost of the rejected build: about 15k tokens and 2 hours, from the alternatives check of 2026-12-13 in the issue body.
- **A repository hook subscription instead of the App event.** The Service has no active repository hook (#4417; `docs/CLUSTER.md:51` names the App webhook), and the route takes the App deliveries only (`src/devops_cli/server/routes/webhooks.py:273-292`).
- **A line in ADR 0015 as well.** ADR 0015 is superseded, so it gets no line (`docs/adr/README.md`, "An accepted record does not change").
- **Leave the two comments of `src/devops_cli/config/defaults.py` at 1005 and 1007-1009 that count "the deliveries of one hook".** They describe the page cap of the same read that this change corrects, and the App-wide list holds the deliveries of all repositories (`src/devops_cli/github/hook_deliveries.py:111-134`), so the comments would state a count that no code sends.

## Open Questions

None. The issue answers each question that it raised, and the plan takes the 4 decisions that the checks of this repository force: the strict grep of the specs against the scenario-name rule of MODIFIED (decision 4), the scope of the two comments of `defaults.py` (decision 9), the `push` sentence of step 8 against `matches_docs_globs` (decision 7), and the person step of the App event against the missing API for the events of an App (the risks above).
