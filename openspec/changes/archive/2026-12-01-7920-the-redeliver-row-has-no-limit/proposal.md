# Proposal

## Why

The `redeliver` row of #7920 has no limit on its requests. It sends a POST for each pending guid, skips the deliveries between the old cursor and the first page, and repeats accepted attempts. After a long stop it spends the hourly request budget of the Service and never reads all failed deliveries.

## What Changes

- Add a session method `listing_page` in `src/devops_cli/github/session.py` that reads one page of a listing with a per-attempt token and returns the next page URL from the Link header. The method `pages` in `src/devops_cli/github/session.py:def pages` cannot do this, because it takes no token and raises past its page cap.
- Cap one redeliver round at 40 POST attempts (`DEFAULT_SERVICE_HOOK_REDELIVER_MAX_ATTEMPTS`) and send the least recently attempted guids first, then the oldest delivery ID.
- Record each accepted POST in `redeliver.json`, save the ledger after each POST, and send no new POST for that guid until GitHub lists a newer delivery for it or the 3-day age limit passes.
- Read the list page by page back to the delivery cursor, at most 12 pages a round (`DEFAULT_SERVICE_HOOK_REDELIVER_MAX_PAGES`), and store the next page cursor in the ledger at the cap.
- Keep the newest success time of each guid in the ledger field `resolved` until the scan ends. A newer failure then stays pending against an older success, and an older failure on a deeper page does not make a newer success pending again.
- Edit the rule IN6 of `docs/SERVICE_PATTERNS.md` to state the caps and the accepted record.
- Change the spec of `roadmap-service-webhooks`: modify the redeliver requirement and add the requirements of the caps, the page cursor, the scan success record, the accepted record and the attempt order.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-webhooks`: A redeliver round caps its POST attempts, A redeliver round reads the backlog with a page cap and a stored cursor, A redeliver scan keeps the newest success of each guid, A redeliver round records each accepted attempt, Redeliver failed App webhook deliveries via App JWT

## Impact

- Code: `src/devops_cli/github/session.py`, `src/devops_cli/github/session_transport.py`, `src/devops_cli/github/hook_redelivery.py`, `src/devops_cli/config/defaults.py`
- Documents: `docs/SERVICE_PATTERNS.md`
- Tests: `tests/github/test_github_session.py`, `tests/github/test_hook_redelivery.py`

## Feasibility

- Premise confirmed against the probe line "The path `src/devops_cli/github/hook_redelivery.py` is a file of the staging commit." and a `read_file` of that file. It shows one GET of a single page in `src/devops_cli/github/hook_redelivery.py:def redeliver_failed_deliveries` and one POST for each pending guid with no cap: src/devops_cli/github/hook_redelivery.py:167:`session.rest("POST", path, token=token)` sits in `src/devops_cli/github/hook_redelivery.py:def _request_attempts` inside a loop over every pending entry.
- The same read shows the cursor jump in `src/devops_cli/github/hook_redelivery.py:def redeliver_failed_deliveries`: the line `next_cursor = max((d.id for d in deliveries), default=ledger.cursor)` takes the newest ID of the one page that the round read.
- The same read shows the order defect that the review found. `src/devops_cli/github/hook_redelivery.py:def _merge_pending` pops a guid on a success (`merged.pop(guid, None)`) and keeps no record of that success. A later round that reads an older failure of the guid on a deeper page would add it again. The plan adds the ledger field `resolved` to hold the newest success time of each guid during one scan.
- Staged constants (`read_file` of `src/devops_cli/config/defaults.py` lines 1015 to 1029): src/devops_cli/config/defaults.py:1017:`DEFAULT_SERVICE_HOOK_DELIVERY_MAX_AGE_DAYS: int = 3`, src/devops_cli/config/defaults.py:1023:`DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE: int = 100` and src/devops_cli/config/defaults.py:1027:`DEFAULT_SERVICE_HOOK_DELIVERY_MAX_PAGES: int = 10`. The last one is the page cap of the metrics row. The plan leaves all three unchanged. It creates two new constants for the redeliver row, with the values 40 and 12.
- The session has no one-page read that takes a token. `src/devops_cli/github/session.py:def pages` takes no `token` and `src/devops_cli/github/session.py:def _follow` raises past the page cap, so neither can stop after 12 pages or return the next URL. The transport method `read_page` in `src/devops_cli/github/session_transport.py` already returns the page and the next URL, and `src/devops_cli/github/session_transport.py:def _exchange` already takes a `token`. The plan adds a `token` argument to `read_page` and a new session method `listing_page` in `src/devops_cli/github/session.py`.
- Preconditions of each called function: the session methods `rest` and the new `listing_page` need a client of the GitHub API over a network (the tests use the fake of `tests/support/fakes/github.py`). `app_jwt` needs the App private key, which a test fixture supplies. `redeliver_failed_deliveries` needs a writable ledger path and no checkout.
- `find_issues` was run in an earlier round for `redeliver hook_redelivery` and found no open item. The body and comment 3 of the issue say that #7938 already merged the continue-after-refusal rule and the first-repository rule, and the code of `_request_attempts` shows both. The plan leaves them unchanged.
- Spec base: `read_spec` of `roadmap-service-webhooks` with the requirement `Redeliver failed App webhook deliveries via App JWT` shows 5 scenarios. The plan modifies that requirement and keeps all 5 scenarios. The text of each requirement of the delta stays under 500 characters.
- Commands and runner capability: each `verify` is `uv run devops ci test <path>` or `uv run devops ci docs`. `uv` and `devops` are in the image tools of the runner, and no program is `NOT_IN_RUNNER`. They run offline with the pod settings `readOnlyRootFilesystem: true` and `runAsNonRoot: true`, and write only to the temp folder of the test. The failure class of a refusal is `test`, whose action is `repair`.
- Request arithmetic: a round of 40 POSTs and 12 list pages is 52 requests. At 7 minutes for each round that is at most 446 requests in an hour, below the budget of 500 in the issue body. The numbers come from the issue body and arithmetic. No tool measured them.
- First checks that the implementation runs: `uv run devops ci test tests/github/test_github_session.py` for the new page read, then `uv run devops ci test tests/github/test_hook_redelivery.py` for the row.

## Existing Tool Considered

gidgethub, which the repository already uses for the GitHub session (ADR 0006), keeps the authenticated session, the rate-limit wait and the Link parse. No open tool caps the POST attempts of one round or keeps a ledger of accepted attempts, so the change builds that logic in the row. Cost to build, keep and fix: about 80k tokens and 3 hours. The change deletes the one-page read and the cursor jump in `redeliver_failed_deliveries`.

## Dependencies

None.
