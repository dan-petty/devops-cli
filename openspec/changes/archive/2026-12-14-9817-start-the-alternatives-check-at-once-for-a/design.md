# Design

## Decisions

- **Unchecked items come by priority, and only they.** `select_items` sorts the unchecked items by `priority_rank` (the rank that refine uses) and then by number. While one exists, the round holds no due recheck. The first pass is shorter and costs less, and a recheck waits for a round with no unchecked item.
- **The cadence is the backlog rule that exists.** `backlog_threshold: 1` makes the row run every `backlog_interval_minutes` (20) while its last round counted one unchecked item. No new setting. The change sets the values in the ConfigMap, which a live change must reach through git.
- **The queue counts the items that a round can take.** An item whose check failed less than `retry_days` ago is in the count `Coverage.unchecked`, but no round takes it, so a round with only such items rechecks. With that count as the queue, a failed item would keep the row at 20 minutes for the whole retry delay and make a recheck round every 20 minutes. `Coverage.takeable` leaves it out and `AlternativesPlan.queue` returns it. The gauge keeps `Coverage.unchecked`, because the failed item still has no check.
- **Two internal keys, each in the batch keys of one row.** `urgent_placed` makes the alternatives row due, and `urgent_checked` makes refine due. One key in both rows would wake refine at the placement, when it can only stop at `NextStep.ALTERNATIVES`. The source `internal` is no GitHub delivery, so no GitHub action can make a model row due.
- **The wake of a placement is a timer.** A new item often loses priority in its first minutes (15 of 17 priority drops happen within 10 minutes). The Service enqueues the key 10 minutes after the placement with `ServiceManager.enqueue_trigger_after`, a `threading.Timer` that the stop of the Service cancels. The timer is the nudge. The selection holds the rule: `_priority_settled` reads the label events of the item (`store.label_changes`), and takes it when its last Priority event is at least 10 minutes old. A lost timer costs at most the 20 minute cadence.
- **The fast lane is a round with the key in its batch.** `_run_alternatives_adapter` reads the key from `batch`, which every runner gets. The round takes P0 and P1 items only, 4 at most. A round with no key is the normal round of parts 1 and 2.
- **The chain is a hook after the row, and a waker.** `run_due_jobs` takes `after_row`, called for each row that succeeded. `service_jobs` builds the hook from a `LaneWaker`, which `create_service_app` binds to `ServiceManager.enqueue_trigger`. A run of the command line has no waker and wakes nothing. The enqueue takes the lock of the other lane for a moment and holds no lock of its own lane, so two lanes cannot wait for each other.
- **`placed_urgent` replaces `placed_critical_or_p0`.** The name said P0 only. It counts P1 now, and the old name would lie.
- **Refine takes every P0 item first.** A stable sort in `_select_round` puts the critical items before the others. The order inside each group stays.

## Rejected alternatives

- **Lower only the interval to 20 minutes with `first_pass_limit` 20.** The ceiling rises to about 4.9 USD a day and past the hourly GitHub content-write window (400).
- **A due rule for the alternatives row from the changes feed.** The feed leaves out the writes of the bot (`except_actor`), and intake writes the priority label as the bot.
- **A due mark between rows.** ADR 0049 removes every due mark, because two paths then decide what is due.
- **A wake at once, with the settle rule in the round only.** The round would find the new label less than 10 minutes old and take nothing. The wake would do no work.
