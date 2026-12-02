# Proposal

## Why

The row `redeliver` asks GitHub again, without end, for a delivery that the Service always refuses (#8033). On 2026-11-30 the Service log held 462 `rejected` deliveries of `check_suite` with only 17 delivery ids, and one id came 30 times. Each accepted redelivery makes a newer failed entry, so the 3-day age limit starts again. A stored page cursor that GitHub answers with 404 also keeps the cursor, and each later round returns 0.

## What Changes

- Add `DEFAULT_SERVICE_HOOK_REDELIVER_MAX_ATTEMPTS_PER_GUID = 5` to `src/devops_cli/config/defaults.py`.
- Add the fields `attempts` and `first_failed_at` to the pending entry of `src/devops_cli/github/hook_redelivery.py`, and keep both when a newer failed delivery replaces the entry of a guid.
- Send no POST for a guid at 5 attempts, and count one attempt after each POST.
- Count the 3-day age limit of a guid from its first failed entry, and read a missing first failed time as the delivery time.
- Clear `page_cursor` and `scan_newest` when GitHub answers 404 for the list request with the stored page cursor, and read the list again from the delivery cursor in the same round.
- Add four requirements to the capability `roadmap-service-webhooks`.
- Tell the new rules in row `IN6` of `docs/SERVICE_PATTERNS.md`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-webhooks`: A redeliver row bounds the attempts of one guid, A redeliver row keeps the attempt count of a guid across its newer failed deliveries, A redeliver row counts the age limit of a guid from its first failed entry, A redeliver row clears a page cursor that GitHub refuses

## Impact

- Code: `src/devops_cli/config/defaults.py`, `src/devops_cli/github/hook_redelivery.py`
- Documents: `docs/SERVICE_PATTERNS.md`
- Tests: `tests/github/test_hook_redelivery.py`

## Feasibility

- The probe answers "The path `src/devops_cli/github/hook_redelivery.py` is a file of the staging commit." and the module holds `def redeliver_failed_deliveries(`.
- The probe answers "The path `docs/SERVICE_PATTERNS.md` is a file of the staging commit." and row `IN6` of that file says "A round sends at most 40 attempts and reads at most 12 list pages.", the two values that the plan changes.
- The probe answers "The path `redeliver.json` is no file of the staging commit. No commit in the history deleted or renamed it." The row writes that ledger at run time under the data directory of the first repository of `service.repos`, so the plan creates no repository file for it.
- The `read_file` call on `src/devops_cli/github/hook_redelivery.py` gave `class PendingDelivery(BaseModel):` and `page_cursor: str | None = None`, so a pending entry holds no attempt count and no first failed time.
- The `read_file` call on `src/devops_cli/github/hook_redelivery.py` gave `def _merge_pending(` and `merged[guid] = PendingDelivery(`, which builds a new entry for a newer failed delivery and keeps neither field.
- The `read_file` call on `src/devops_cli/github/hook_redelivery.py` gave `def _attempt_order(` and `def _request_attempts(`, which order and cap the entries by the last attempt only.
- The `read_file` call on `src/devops_cli/github/hook_redelivery.py` gave `if _is_not_found(error):` and `_set_unresolved_gauge(0)`, which return 0 and keep the stored page cursor.
- The `read_file` call on `src/devops_cli/config/defaults.py` gave `DEFAULT_SERVICE_HOOK_DELIVERY_MAX_AGE_DAYS: int = 3`, `DEFAULT_SERVICE_HOOK_REDELIVER_MAX_ATTEMPTS: int = 40` and `DEFAULT_SERVICE_HOOK_REDELIVER_MAX_PAGES: int = 12`.
- The `read_file` call on `src/devops_cli/roadmap/run.py` gave `def _run_redeliver_adapter(` and `from devops_cli.github.hook_redelivery import redeliver_failed_deliveries`, so the caller keeps its keyword arguments and the plan changes no signature.
- The `read_file` call on `src/devops_cli/github/session.py` gave `def listing_page(`, which reads one page of the delivery list and returns the URL of the next page.
- The `read_file` call on `tests/github/test_hook_redelivery.py` gave `class _RedeliverFake:` and `def test_no_app_webhook_404_or_empty_exits_cleanly_with_zero_gauge(`, so the tests double the GitHub client and the new tests join that module.
- The `read_file` call on `tests/roadmap/test_roadmap_limit_classes.py` gave `("prefix", "CONST_ROADMAP_", "tests/roadmap/test_roadmap_limit_classes.py"),`, so that registry counts the `CONST_ROADMAP_` and `DEFAULT_ROADMAP_` prefixes only and needs no row for the new `DEFAULT_SERVICE_` constant.
- The `read_file` call on `tests/roadmap/test_roadmap_intervals.py` gave `INTERVALS = sorted(` and `and name.endswith(("_INTERVAL_MINUTES", "_POLL_INTERVAL_SECONDS"))`, so its census counts no new constant.
- The plan calls `redeliver_failed_deliveries`; its preconditions are a client of the GitHub API and a network. The tests double that client with `class _RedeliverFake:`, so no test reaches the network.
- The plan calls `listing_page`; its preconditions are a client of the GitHub API and a network, and the fake answers each list page of the test, so no test reaches the network.
- The verify `uv run devops ci test tests/github/test_hook_redelivery.py` runs the `test` row of `devops ci` from the runner image, and its failure class is `test`. The plan adds no program, so no program is `NOT_IN_RUNNER`; the pod sets `readOnlyRootFilesystem: true`, `runAsNonRoot: true` and `capabilities.drop: ALL`, and each test writes its ledger under the pytest temporary directory.
- The verify `uv run devops ci docs` is the `docs` row of `devops ci` in the runner image. The plan adds no program and claims no failure class for that row.
- The first check against the real system is `uv run devops gh api 'app/hook/deliveries?per_page=100'`, which names each refused guid and how often GitHub lists it.
- The second check reads the ledger `redeliver.json` under the data directory of the first repository of `service.repos`, and names the attempt count, the first failed time and the page cursor of each guid.
- The issue says that no log shows a 404 answer of GitHub for a stored page cursor, and this run did not check that answer: the new test doubles the session.

## Existing Tool Considered

The alternatives check of 2026-12-01 records a verdict of no tool and names no tool: no open, maintained tool bounds per-guid webhook redelivery or clears a refused page cursor, and gidgethub is only the REST transport of the project (ADR 0006). The change builds its own code in the hook redelivery module: 15000 tokens to build, 5000 tokens to keep and fix, and about 2 hours of elapsed time. It deletes no internal code: it changes `PendingDelivery`, `_merge_pending`, `_attempt_order`, `_request_attempts` and `redeliver_failed_deliveries`.

## Dependencies

None.
