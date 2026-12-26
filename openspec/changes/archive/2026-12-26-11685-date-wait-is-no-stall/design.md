# Design

## Decisions

- **The age starts at the recorded date.** `is_stalled` takes the smaller of the phase age and the time since `refine.wait_until`. One rule covers the time before the date and the stall time after it, in which the refine job takes the item.
- **The wait is in force only in the phases in which refine takes an item, and only for the present text.** The key stays in the record when a person sets the item Ready or edits the body, and then another job takes the item, so the stall check stays.
- **An item whose next step is a command of an agent (`agent`) counts as stalled, as before.** The evidence:
  - No date ends that wait. `refine.agent_latest_start` is the last day on which the data that the commands read still exists (`agent_retention_days` in `src/devops_cli/roadmap/post_merge_step.py`). It is a limit for the start and no reason to wait.
  - No job of the Service runs the command. `docs/CLUSTER.md` gives the alert to an agent, which moves each listed item on. The inbox line of the class `agent` alone sends no message.
  - `has_person_cause` leaves the step `agent` out, and it names `person`, `split` and `failed`.

## Rejected alternatives

- **Call `_date_wait_active` of `due.py`.** It gives no active wait for an item with a verdict of the alternatives check (`due.py`), and `due.py` imports `phase.py`, so the import would be a cycle.
- **Leave out an item with a date wait for all time.** Then a refine job that does not take the item after the date gives no alert.
- **Leave out an `agent` item before `refine.agent_latest_start`.** The alert would then start on the day after which the commands read no data.
