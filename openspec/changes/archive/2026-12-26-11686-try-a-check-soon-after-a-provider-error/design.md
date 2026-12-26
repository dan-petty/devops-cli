# Design

## Decisions

- **One small module for the rule.** `due.py` is a module of pure predicates that `metrics.py` and `watch_row.py` import. It imports the rule and not `alternatives.py`, which runs the agent.
- **The delay is the wait of the class in `RETRY_AFTER`.** Refine and stage read the same table, so the change adds no setting for the time.
- **The number of early tries is a constant.** `CONST_ROADMAP_ALTERNATIVES_EARLY_TRIES` only decides when `roadmap.alternatives.retry_days` applies, which is the setting that a person tunes.
- **An urgent item has no shorter delay.** `retry_after` gives 5 minutes to a P0 or P1 item. With 3 early tries, a provider that is down for 20 minutes would then hold the most urgent items for 3 days.
- **The count belongs to one text.** The record holds the hash of the text beside the count, as `stage.plan_defects_body` does for the refused plans of an item.
- **`due_jobs` gets the setting as a field of `DueSubject`.** The function reads no settings, as for `effort_passes`.

## Rejected alternatives

- **Read `alternatives.failed_error` in place of a new key.** The key holds the name of the exception type. A rule on it would copy `CLASS_BY_EXCEPTION` of `src/devops_cli/roadmap/failure.py` as a list of names. The failure class is the value that gives `infra=true`.
- **Use `alternatives.attempts` as the count.** `check_out_with_attempt` in `src/devops_cli/roadmap/checkout.py` adds 1 for each check-out, with no regard to the cause or the text.
- **A new setting for the short delay.** No person needs another value for this job than for refine and stage.
