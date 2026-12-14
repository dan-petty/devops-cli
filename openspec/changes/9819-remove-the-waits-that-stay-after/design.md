# Design: #9819

## Context

The owner goal of 2026-12-13 gives a new P0 or P1 issue at `status/ready` in minutes. The alternatives wait is a separate issue (#9817, merged). Three waits stay after it. This change removes the first two. The third has no data to read today and goes to #9899.

Facts read on `origin/main` on 2026-12-14:

- `_comment_cap` counts every comment that holds `CONST_ROADMAP_REFINE_COMMENT_MARKER` in the window (`src/devops_cli/roadmap/refine/refine.py:4410-4435`), and the window is 2 comments in 24 hours (`src/devops_cli/config/constants.py:3912-3913`). The issue names 8 items with the same 24-hour gap and P0 #9624 at 24.9 hours, whose refine comments are event lines with no question.
- `_failed_lately` adds `retry_after(klass)` to `refine.failed_at` (`src/devops_cli/roadmap/refine/refine.py:4459`). `RETRY_AFTER` gives `provider`, `ci_infra`, `plan_defect` and `spend_limit` 1 hour, and `parser` and `plan_unreadable` 6 hours (`src/devops_cli/roadmap/failure.py:203-213`). The items whose first refine result was error, blocked or retry have a ready p50 of 555 to 1631 minutes.
- The refine row is due every 7 minutes by default (`docs/CLUSTER.md:70`), so a 5-minute wait is shorter than one round.
- The judge result line holds `round`, the count `findings` and `body_hash`, and no finding type (`src/devops_cli/roadmap/refine/refine_judge.py:165-182`, `docs/roadmap/job-success.md:31`). A refusal records its first open finding as `refine.failure` and all findings as `refine.judge_findings` on the item (`src/devops_cli/roadmap/refine/refine.py:4940-4946`, `:6951-6958`, `docs/roadmap/refine.md:155-156`), and the round report line ends with `Last error: {error}` (`src/devops_cli/lang/en/messages.py:3288`).

## Goals

- A P0 or P1 item is not held by the cap for a status line, a wait line or a link to the question of another item.
- A P0 or P1 item that fails with a `provider`, `ci_infra` or `spend_limit` error is taken again within one refine round.
- The reason of the cap names what it counted.

## Non-Goals

- Part 3 of #9819, the judge refusals (#9899).
- The wait of the stage row. The stage row is due every 37 minutes (`docs/CLUSTER.md:70`), and this change's target is `status/ready`, which refine sets. A later change can pass the Priority of the item at the call site of the stage row (`src/devops_cli/roadmap/stage/stage.py:639`).
- The wait of the intake row and the `retry_after` of a job ledger. Intake holds a `Subject` whose item can be absent, and the ledger holds the failed rounds of a job rather than the wait of an item.

## Decisions

### The cap counts only the comments that ask a person a question, for a P0 or P1 item

A comment asks a person a question when it is an owner-question frame or a link to the frame of another item. `owner_question.asks_a_person` decides this offline: it reads the frame marker `<!-- owner-question:<hash> -->` and the link line `The owner question of this item is on #<n>:` (`src/devops_cli/roadmap/owner_question.py:30-36`, `:90-104`). A status line and a wait line are the event line of `step_comment` (`src/devops_cli/roadmap/refine/refine.py:2914-2918`), so they ask no person. The cap keeps its value of 2 and its window of 24 hours for every item, and it keeps its place in the selection: a P0 or P1 item that reaches the cap on questions still waits on a person.

Rejected: exempt the status and alternatives comments by their kind. That needs a list of kinds, and a status line of a new kind that the list lacks still uses the cap.

Rejected: keep the cap as it is. The issue names 8 items with the same 24-hour gap and P0 #9624 at 24.9 hours, and the target is a p50 under 1 hour.

Rejected: lift the cap for a P0 or P1 item. A round posts a comment on every changed result, so an item on which another bot answers each line would post without a bound. The cap on questions keeps that bound where it matters.

### A P0 or P1 item waits 5 minutes for `provider`, `ci_infra` and `spend_limit`

`failure.py` holds `URGENT_RETRY_CLASSES` (the three classes) and `URGENT_RETRY_AFTER` (5 minutes). `retry_after(recorded, priority=None)` returns the short wait for a class of that set when the Priority is in `CONST_ROADMAP_URGENT_PRIORITIES` (`src/devops_cli/config/constants.py:4532-4534`). The refine round passes the Priority of the item.

The value of 5 minutes is shorter than the interval of the refine row (7 minutes by default), so the next round takes the item, and a provider outage that lasts longer than 5 minutes costs one failed call per round instead of one per hour. `parser` and `plan_defect` keep their wait: a reply that never validates needs a new prompt rather than a new try, and the plan-defect wait guards the return to New.

Rejected: probe the provider and retry when it answers. `RETRY_AFTER` is a fixed table with no probe (`src/devops_cli/roadmap/failure.py:203-213`). A probe sends a model request for each held item, and it answers about the provider only: `ci_infra` holds a host or a git failure and `spend_limit` holds a key that a person must raise, which a probe cannot tell from a short outage. A probe saves at most the 5 minutes of the wait.

Rejected: keep 1 hour. The issue reports a ready p50 of 555 to 1631 minutes for these classes, and the target is a p50 under 1 hour.

### Part 3 goes to #9899

The group key would be the first open finding of a refusal. Read on 2026-12-14: the `refine_judge` result line holds no finding text, the item record holds `refine.judge_findings` only while the refusal is open, and 215 open and 400 closed issues hold none (`src/devops_cli/roadmap/refine/refine_judge.py:165-182`, `docs/roadmap/refine.md:155-156`). Loki counts 162 refused and 226 approved `refine_judge` lines in 14 days (41.8% refused), and no source gives the finding of any of them. A fix of the largest group would be a guess, so this change builds none (`AGENTS.md` rule 2). #9899 adds the first finding to the refusal line and then does the grouping and the fix. The check of the third acceptance criterion is the refused share of all `refine_judge` lines from Loki.

### The wait stays a table in `failure.py`, and tenacity does not carry it

The wait is stored on the item (`refine.failed_at`, `refine.failed_class`) and read by a later round, possibly after a Service restart. A `wait_fixed` of tenacity applies to the calls of one process (`src/devops_cli/github/rate_limiter.py:1924`), so it cannot carry this wait. The change adds two constants and one argument, about 10 lines.

## Risks

- A P0 or P1 item on which another bot answers each refine comment can carry more event lines than before. A round posts a comment only on a changed result (`roadmap-refine/comments`), and the store refuses a repeat comment, so the number of lines follows the number of distinct results. The cap still stops a third question in 24 hours.
- A provider outage that lasts an hour costs about 8 failed calls for each held P0 or P1 item instead of 1. The calls stay bounded by the interval of the refine row and by the hourly GitHub budget, and each held item costs one model call per round.
- A short wait can make a refused judge reply run its three tries sooner. The tries stay at `refine.max_tries` 3 (`src/devops_cli/config/constants.py:3935`), and the change does not raise it.

## Migration

None. The change adds no key to a record and reads no new field of one. An item that waits today keeps its `refine.failed_at` and takes the shorter wait at the next round.

## Open Questions

None.
