# Design

## Decisions

- **Keep a per-guid attempt count in the ledger and save it after each attempt.**: The count survives a restart, and a newer failed entry of the same guid does not reset it.
- **Cap the per-guid attempt count at 5.**: The cap allows a few transient recoveries and keeps one guid to a small part of the 40-attempt round.
- **Count the 3-day age limit of a guid from its first failed entry, and keep that time when a newer failed delivery replaces the pending entry.**: Each newer failed entry would start the 3 days again, so the guid would never age out.
- **Clear the page cursor and the newest scan id on a 404 of the list request with that cursor, and read the list again from the delivery cursor in the same round.**: The cursor is invalid, so the scan restarts from the delivery cursor and later rounds work.
- **Read a pending entry that holds no first failed time from its delivery time, and read a missing attempt count as 0.**: A ledger that an earlier version wrote holds neither field, and the row must read it without an error.
- **Leave the caller unchanged: the staged `src/devops_cli/roadmap/run.py` holds `def _run_redeliver_adapter(`, which passes the same keyword arguments.**: The plan changes no signature, so the import in the caller and the module duration snapshot stay correct.

## Rejected alternatives

- **Bound one round only, with no per-guid count.**: That is the cap of #7920: the staged `src/devops_cli/config/defaults.py` holds `DEFAULT_SERVICE_HOOK_REDELIVER_MAX_ATTEMPTS: int = 40`, and each later round sends the same requests again.
- **Stop the redelivery of a guid on its delivery status code.**: A 403 can be temporary, and #8033 asks for a bound on the requests, not on a status code.
- **Count the 3-day age limit from the newest failed entry of the guid.**: The Service log of 2026-11-30 held one delivery id 30 times (#8033), so the age would start again on each newer entry.
- **Keep a stored page cursor that GitHub answers with 404.**: The staged `src/devops_cli/github/hook_redelivery.py` holds `page_cursor=backlog.next_url,`, which stores the cursor again, and each later round returns 0.
- **End the scan on any 4xx answer of the list request.**: The staged `src/devops_cli/github/hook_redelivery.py` holds `if _is_not_found(error):`, which treats only 404 as clean, and a 401 or a 403 must reach a person.
- **One attempt for each guid.**: One transient refusal would drop the delivery: the staged `src/devops_cli/github/hook_redelivery.py` holds `ledger.pending[guid] = entry.model_copy(`, which keeps a refused attempt pending.
- **Forty attempts for one guid.**: One guid could use the whole round cap: the staged `src/devops_cli/config/defaults.py` holds `DEFAULT_SERVICE_HOOK_REDELIVER_MAX_ATTEMPTS: int = 40`.

## Unchanged references

- `src/devops_cli/roadmap/run.py` (import): The adapter imports redeliver_failed_deliveries and calls it with the same keyword arguments, and the plan changes no signature.
