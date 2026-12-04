# Design: #8185

## Decisions

- **The rule of #4795 ends the wait of the step `failed` too.** `_set_by_older_rules` at `src/devops_cli/roadmap/refine/refine.py:3018` already compares the recorded version with `CONST_ROADMAP_REFINE_RULES_SINCE` for a wait on a person and for a blocked wait. The new rule reads the same version for `failed`, so the change adds no setting, no new check and no timer, which the issue forbids.
- **A `failed` record with no version counts as older.** A round that records a job failure writes the version, so a failed record with none comes from a round of the older rules. The wait on a person keeps its fallback to the time of refine's last comment, because a round that writes no proposal leaves no version on an item that never failed.
- **A round that records a job failure writes `refine.rules` in `_failure_marks`.** `_failure_marks` at `src/devops_cli/roadmap/refine/refine.py:5085` is the one place that writes `refine.tries` and `refine.failed_check` for a round whose job failed, and `_refine_marks` writes the version only for a proposal at `src/devops_cli/roadmap/refine/refine.py:5225`.
- **The new round counts its tries from 1.** `_tries_on` at `src/devops_cli/roadmap/refine/refine.py:3931` counts the tries of the record while the body hash matches, and the body of a failed item is unchanged, so the round would record `failed` again without the reset. The limit of 3 tries, `CONST_ROADMAP_REFINE_MAX_TRIES` at `src/devops_cli/config/constants.py:3828`, is 3.
- **Only the step `failed` restarts the count.** A `retry` record with no version from a round of the older rules keeps counting its tries. Without that, each round would start at 1, the item would never reach the limit of 3, and every refine run would spend a model call on it.
- **The rules time is 2026-12-03T18:00:00Z.** `CONST_ROADMAP_REFINE_RULES_SINCE` at `src/devops_cli/config/constants.py:3839` holds `datetime(2026, 12, 3, 16, 0, 0, tzinfo=UTC)` for the rule of #8248, and a failed record that holds that time is not older than it. The comment of the constant asks for a later time in each change to a rule that sets a next step.
- **The guide states the rule.** `docs/roadmap/refine.md` tells a person what ends the step `failed`: its Job failures section and its table of the record name the new round and the key.

## Rejected alternatives

- **Date a `failed` record with no version by the time of refine's last comment, as the person wait does.** The record of a job failure writes no such time: `_record_unwritten` at `src/devops_cli/roadmap/refine/refine.py:5112` writes the body hashes, the step and the failure marks. A round would read the comments of each of the 18 failed items to date the wait, for an answer that the missing version already gives.
- **Clear `refine.tries` when the selection ends the wait.** The selection writes nothing: `consider` at `src/devops_cli/roadmap/refine/refine.py:3554` appends the item to `self.selected`, and the round writes the record after the model call. The reset belongs to the count in `_tries_on`.
- **Add a retry timer or a setting for the wait of a failed item.** The issue forbids a new setting, a new check and a timer, and the limit stays at `CONST_ROADMAP_REFINE_MAX_TRIES` 3 (`src/devops_cli/config/constants.py:3828`).
- **Keep the rules time at 2026-12-03T16:00:00Z.** The items that failed before the new code get their round, and an item that the new code fails records the same time, which is not older than the constant, so a later release that ends its cause could not end its wait.
