# Proposal: #9819

## Why

#9819: the owner goal of 2026-12-13 is a new P0 or P1 issue at `status/ready` in minutes. The alternatives wait is a separate issue. Three waits stay after it: the cap on refine's comments, the retry wait of a failed model call, and the retries that a refused judge reply costs. The 219 P0 and P1 issues created since 2026-11-29 show the cost: P0 #9624 reached Ready 24.9 hours after creation, its refine comments came at 22:41 and 23:40 and then stopped, and the items whose first refine result was error, blocked or retry have a ready p50 of 555 to 1631 minutes. The target of the issue: every P0 and P1 item that needs ready, p50 under 1 hour and p90 under 6 hours from creation.

Two of the three waits are decidable now. The comment cap counts every comment of refine, so it holds a P0 or P1 item that only carries a status line or a wait line. The retry wait of a failed model call is the same for every item: 1 hour for `provider`, `ci_infra` and `spend_limit`, and 6 hours for `parser`.

## What Changes

- The cap on refine's comments counts only the comments that ask a person a question for an item whose Priority is in `CONST_ROADMAP_URGENT_PRIORITIES` (P0 and P1). A status line and a wait line count toward the cap for a P2 or P3 item only. A link to the question of another item asks a person a question, so it counts for every item.
- `retry_after` takes the Priority of the item. A P0 or P1 item waits 5 minutes for the classes `provider`, `ci_infra` and `spend_limit`, and the wait of `RETRY_AFTER` otherwise. The refine row is due every 7 minutes, so its next round takes the item.
- The reason of the cap, and the warning that the cap logs, name the questions of a P0 or P1 item.
- Documents: `docs/CLUSTER.md` and `docs/roadmap/refine.md`, and the document of the fixed check or prompt of part 3.
- Part 3 of the issue: the round groups the judge refusals of the last 14 days by their first open finding, reports the groups in the pull request, and fixes the largest group with a regression case. See Feasibility: the `refine_judge` result line holds no finding, but the item record and the round report line do. The fix itself depends on the largest group, so its code is named when the groups are read (task 4.3).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-refine/selection`: the requirement about the cap on refine's comments counts only the comments that ask a person a question for a P0 or P1 item.
- `roadmap-refine/writes`: the requirement about the failed model call waits for the wait of the class and the Priority of the item.
- `roadmap-failure-taxonomy`: a new requirement for the short wait of an urgent item.

## Impact

- Code: `src/devops_cli/roadmap/owner_question.py` (one predicate), `src/devops_cli/roadmap/refine/refine.py` (the cap and one call of `retry_after`), `src/devops_cli/roadmap/failure.py` (the urgent classes and the short wait), `src/devops_cli/lang/en/messages.py` (two texts).
- Cost: a P0 or P1 item that a provider error holds is tried again every refine round (7 minutes by default) instead of every hour, so a long provider outage costs about 8 failed calls an hour for each item it holds, against 1 today. The calls are bounded by the interval of the refine row and by the hourly GitHub budget.
- GitHub requests: none new. The cap and the wait read the same listing and the same comments.
- Risk: a P0 or P1 item on which another bot answers each refine comment can carry more event lines than before. The round posts a comment only on a changed result (`roadmap-refine/comments`), and the store refuses a repeat comment, so the number of lines follows the number of distinct results.
- The change fits one pull request. Part 3 is built in the same pull request: its source change is named after the groups are read, and the change stays one pull request because the three parts share the goal of #9819.

## Feasibility

Read on `origin/main` on 2026-12-14:

- `_comment_cap` counts every comment that holds `CONST_ROADMAP_REFINE_COMMENT_MARKER` in the window (`src/devops_cli/roadmap/refine/refine.py:4410-4435`), and the window is 2 comments in 24 hours (`src/devops_cli/config/constants.py:3912-3913`). Its own test writes event lines only (`tests/roadmap/refine/test_roadmap_refine_comment_cap.py:46-50`), and the refine comments of P0 #9624 in the issue body are event lines with no question. So the cap holds an item that asks a person nothing.
- `_failed_lately` adds `retry_after(klass)` to `refine.failed_at` (`src/devops_cli/roadmap/refine/refine.py:4459`), and `RETRY_AFTER` gives `provider`, `ci_infra`, `plan_defect` and `spend_limit` 1 hour and `parser` and `plan_unreadable` 6 hours (`src/devops_cli/roadmap/failure.py:203-213`). `retry_after` reads no Priority.
- `CONST_ROADMAP_URGENT_PRIORITIES` holds `P0-Critical`, `P0` and `P1-High` (`src/devops_cli/config/constants.py:4532-4534`). The refine row is due every 7 minutes by default (`docs/CLUSTER.md:70`), so a 5-minute wait is shorter than one round.
- An owner-question frame is a comment that holds `<!-- owner-question:<hash> -->`, and a link to the question of another item opens `The owner question of this item is on #<n>:` (`src/devops_cli/roadmap/owner_question.py:30-36`, `:90-104`). A status or wait comment is the event line of `step_comment` (`src/devops_cli/roadmap/refine/refine.py:2914-2918`, `src/devops_cli/lang/en/messages.py:3062-3079`). So a comment that asks a person a question is decidable offline, with no model call.
- Part 3 holds its premise, with a narrower source than the first plan read. The `refine_judge` result line holds `round`, the count `findings` and `body_hash`, and no finding type (`src/devops_cli/roadmap/refine/refine_judge.py:165-182`, `docs/roadmap/job-success.md:31`). A refusal records its first open finding in three other places. `_refusal` returns a `JobFailure` whose error is the first open finding and whose `findings` are all of them (`src/devops_cli/roadmap/refine/refine.py:4940-4946`). The round stores the error as `refine.failure` and all findings as `refine.judge_findings` on the item (`refine.py:6951-6958`, `docs/roadmap/refine.md:155-156`). The round puts the error in the report line `refine_failure_line`, which ends with `Last error: {error}` (`src/devops_cli/lang/en/messages.py:3288`, `refine.py:5314`, `refine.py:6048`). The refine result line of a refusal also names the failed check `judge_refused` as `failed_1` (`docs/roadmap/job-success.md:30`), so `devops roadmap eval grades` counts the refusals by check with no cap (`docs/roadmap/job-success.md:83`). So the refusals can be grouped by the first open finding: count the refusals with `devops roadmap eval grades --window 7d`, and read the finding text of each from the item records of `refine.failure` and from the report lines. The first finding is free text, so the grouping puts findings with the same leading rule into one group by reading them, not by a new classifier.
- No issue carries a follow-up for part 3: `devops gh issue list --state all --search "judge refusals by finding"` finds only #9819 and the closed #8182, #5905, #4867 and #5840. So part 3 stays in this change.

## Existing Tool Considered

`tenacity` (Apache-2.0) is the tool of the alternatives check of the issue, with the verdict `in-use`: the repository already uses it. It covers a wait policy for each exception class, and it lacks the comment cap and the finding of each judge refusal. The wait of this change is not a retry inside one process: refine records `refine.failed_at` and `refine.failed_class` on the item, and a later round reads them (`src/devops_cli/roadmap/refine/refine.py:4445-4460`). A `wait_fixed` of tenacity applies to the calls of one process, as `src/devops_cli/github/rate_limiter.py:1924` shows, so it cannot carry a wait across two rounds and a Service restart. The change therefore keeps the table of `failure.py` and adds one entry to it and one predicate: about 10k tokens and 2 hours, against the estimate of the proposal of the item for the three waits (15k tokens and 3 hours). The change deletes no module and no helper. Part 3 needs no tool: it reads data that the Service already writes. It replaces the unconditional count of `_comment_cap` (`src/devops_cli/roadmap/refine/refine.py:4421-4425`) and the class-only call of `retry_after` (`:4459`).
