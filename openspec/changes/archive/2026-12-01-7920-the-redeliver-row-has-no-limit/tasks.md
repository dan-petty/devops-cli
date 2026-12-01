# Tasks

## 1. Add a one-page read with a token to the GitHub session

Kind: behavior. Reads: `src/devops_cli/github/session.py`, `src/devops_cli/github/session_transport.py`, `tests/github/test_github_session.py`. Changes: `src/devops_cli/github/session.py`, `src/devops_cli/github/session_transport.py`, `tests/github/test_github_session.py`.
Adds: `listing_page`

- [x] 1.1 In `tests/github/test_github_session.py` write a test that the session method `listing_page`, called with a path and a `token` function, returns the decoded page and the next URL of its Link header, sends the token as the Bearer header, and returns None for the next URL on a page with no `rel="next"` link. It fails first because the method does not exist
  - Verification: `$ uv run devops ci test tests/github/test_github_session.py` fails on the base
- [x] 1.2 In `src/devops_cli/github/session_transport.py` add the argument `token: Callable[[], str] | None = None` to `read_page` of the async API class and of `RestTransport`, and pass it to `_exchange`. In `src/devops_cli/github/session.py` add the method `listing_page(path, *, token=None)` next to `pages`. It calls the transport `read_page` with `number=1` and returns the answer and the next URL. Keep the pacing, the retries and the origin hook that `rest` has
  - Verification: `$ uv run devops ci test tests/github/test_github_session.py` passes

## 2. Cap attempts, record accepted attempts, rotate the order

Kind: behavior. Reads: `src/devops_cli/github/hook_redelivery.py`, `src/devops_cli/config/defaults.py`, `tests/github/test_hook_redelivery.py`. Changes: `src/devops_cli/github/hook_redelivery.py`, `src/devops_cli/config/defaults.py`, `tests/github/test_hook_redelivery.py`.
Adds: `DEFAULT_SERVICE_HOOK_REDELIVER_MAX_ATTEMPTS`, `_attempt_order`

- [x] 2.1 In `tests/github/test_hook_redelivery.py` write tests for `redeliver_failed_deliveries`: (1) 100 pending guids and an accepting fake give 40 POSTs and 60 guids with no last attempt time; (2) a guid accepted in one round gets no POST in the next round while the list holds no newer entry, and a newer failed entry clears the record and gets one POST; (3) the fake accepts 39 POSTs and raises `GitHubRateLimitError` on the 40th, and the ledger holds 39 accepted records; (4) 60 guids at 10:00 and 40 guids at 09:00 send the 40 guids of 09:00, oldest delivery ID first; (5) the scenario `One round for each App` of the requirement `Redeliver failed App webhook deliveries via App JWT`: a second round on the same ledger file sends no attempt for a guid that the first round accepted. They fail first because the row has no cap and no record
  - Verification: `$ uv run devops ci test tests/github/test_hook_redelivery.py` fails on the base
- [x] 2.2 Add `DEFAULT_SERVICE_HOOK_REDELIVER_MAX_ATTEMPTS: int = 40` with a comment to `src/devops_cli/config/defaults.py`, after `DEFAULT_SERVICE_HOOK_DELIVERY_MAX_PAGES`. In `src/devops_cli/github/hook_redelivery.py` add the fields `last_attempt_at: datetime | None` and `accepted: bool` to `PendingDelivery`. Add `_attempt_order`, which skips accepted entries and sorts by `last_attempt_at` (none first), then by `id`. Change `_request_attempts` to take the ledger and its path, send at most the cap of POSTs, set `last_attempt_at` after each POST, set `accepted` after a 2xx answer, and save the ledger after each POST. Keep the rules that a refused identity or a rate limit ends the round and that another refusal is raised after the last attempt. A newer entry in `_merge_pending` replaces the old one, which clears the record
  - Verification: `$ uv run devops ci test tests/github/test_hook_redelivery.py` passes

## 3. Read the backlog page by page with a stored cursor

Kind: behavior. Reads: `src/devops_cli/github/hook_redelivery.py`, `src/devops_cli/github/session.py`, `src/devops_cli/config/defaults.py`, `tests/github/test_hook_redelivery.py`. Changes: `src/devops_cli/github/hook_redelivery.py`, `src/devops_cli/config/defaults.py`, `tests/github/test_hook_redelivery.py`.
Adds: `DEFAULT_SERVICE_HOOK_REDELIVER_MAX_PAGES`, `_read_backlog`

- [x] 3.1 In `tests/github/test_hook_redelivery.py` extend the fake of the list so that it answers pages with a Link header and a cursor query. Write tests for `redeliver_failed_deliveries`: (1) delivery cursor 1000 and 1,300 newer deliveries on 13 pages give 12 GET requests, a stored page cursor for page 13 and the delivery cursor at 1000; (2) 1,000 newer deliveries on 10 pages and delivery 1000 on page 11 give 11 GET requests, 1,000 pending deliveries, the delivery cursor at the newest ID and no page cursor; (3) a success on an older page does not clear a newer pending failure of the same guid; (4) a round after (1) continues from the stored page cursor; (5) the scenario `A newer success is not undone by an older failure on a later round`: round one lists a success for a guid at 10:05 on page 12 and stops at the page cap, round two lists a failure for the same guid at 10:00 on page 13, and the guid is not pending and gets no POST; (6) the ledger holds no `resolved` entry after the scan ends. They fail first because the row reads one page and keeps no success record
  - Verification: `$ uv run devops ci test tests/github/test_hook_redelivery.py` fails on the base
- [x] 3.2 Add `DEFAULT_SERVICE_HOOK_REDELIVER_MAX_PAGES: int = 12` to `src/devops_cli/config/defaults.py`. Add the fields `page_cursor: str | None`, `scan_newest: int | None` and `resolved: dict[str, datetime]` to `RedeliverLedger` in `src/devops_cli/github/hook_redelivery.py`. Add `_read_backlog`, which calls the session method `listing_page` with the JWT, starts at the stored page cursor or at the first page, and follows the next URL. It stops at an entry at or below the delivery cursor, at an entry older than the 3-day cutoff, at the last page, or after 12 pages. At the cap it returns the next URL. Replace the one GET and the cursor jump in `redeliver_failed_deliveries`: when the scan ends, set the delivery cursor to `scan_newest` (the newest ID of the first page of the scan), clear the page cursor and clear `resolved`. At the cap, store the page cursor, `scan_newest` and `resolved`, and keep the delivery cursor. Keep the 404 handling of the list. Change `_merge_pending` to take `resolved`: a success sets `resolved[guid]` to the newest success time and clears the pending entry only when the success is newer than that entry; a failure is ignored when its `delivered_at` is not later than `resolved[guid]`. Prune `resolved` entries older than the 3-day cutoff
  - Verification: `$ uv run devops ci test tests/github/test_hook_redelivery.py` passes

## 4. Document the caps and the accepted record

Kind: other. Reads: `docs/SERVICE_PATTERNS.md`. Changes: `docs/SERVICE_PATTERNS.md`.

- [x] 4.1 In the table of `docs/SERVICE_PATTERNS.md`, edit the rule IN6: a round sends at most 40 attempts and reads at most 12 list pages, it stores a page cursor and continues in the next round, it records an accepted attempt until GitHub lists a newer delivery of the guid, it keeps the newest success of each guid until the scan ends, and it sends the least recently attempted guids first
  - Verification: `$ uv run devops ci docs` passes
- [x] 4.2 Edit the rule IN6 in `docs/SERVICE_PATTERNS.md` to state the caps, the page cursor, the accepted record and the attempt order
  - Verification: `$ uv run devops ci docs` passes

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
