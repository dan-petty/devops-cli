# Proposal: #9819

## Why

#9819: the owner goal of 2026-12-13 is a new P0 or P1 issue at `status/ready` in minutes. The alternatives wait is a separate issue. Three waits stay after it: the cap on refine's comments, the retry wait of a failed model call, and the retries that a refused judge reply costs. The 219 P0 and P1 issues created since 2026-11-29 show the cost: P0 #9624 reached Ready 24.9 hours after creation, its refine comments came at 22:41 and 23:40 and then stopped, and the items whose first refine result was error, blocked or retry have a ready p50 of 555 to 1631 minutes. The target of the issue: every P0 and P1 item that needs ready, p50 under 1 hour and p90 under 6 hours from creation.

Two of the three waits are decidable now. The comment cap counts every comment of refine, so it holds a P0 or P1 item that only carries a status line or a wait line. The retry wait of a failed model call is the same for every item: 1 hour for `provider`, `ci_infra` and `spend_limit`, and 6 hours for `parser`.

## What Changes

- The cap on refine's comments counts only the comments that ask a person a question for an item whose Priority is in `CONST_ROADMAP_URGENT_PRIORITIES` (P0 and P1). A status line and a wait line count toward the cap for a P2 or P3 item only. A link to the question of another item asks a person a question, so it counts for every item.
- `retry_after` takes the Priority of the item. A P0 or P1 item waits 5 minutes for the classes `provider`, `ci_infra` and `spend_limit`, and the wait of `RETRY_AFTER` otherwise. The refine row is due every 7 minutes, so its next round takes the item.
- The reason of the cap, and the warning that the cap logs, name the questions of a P0 or P1 item.
- `devops roadmap explain` uses the same wait function, so its reason names the short wait of a P0 or P1 item.
- Documents: `docs/CLUSTER.md`, `docs/roadmap/refine.md` and `docs/ROADMAP_WORKFLOW.md` (the Refine row of the job-record table names the wait of the class).
- Part 3 of the issue (group the judge refusals by finding and fix the largest group) is not in this change. Its data does not exist: see Feasibility. It is the follow-up issue #9899.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-refine/selection`: the requirement about the cap on refine's comments counts only the comments that ask a person a question for a P0 or P1 item.
- `roadmap-refine/writes`: the requirement about the failed model call waits for the wait of the class and the Priority of the item.
- `roadmap-failure-taxonomy`: a new requirement for the short wait of an urgent item.
- `roadmap-explain`: the requirement about the refine failure wait names the wait of the class and the Priority of the item.

## Impact

- Code: `src/devops_cli/roadmap/owner_question.py` (one predicate), `src/devops_cli/roadmap/refine/refine.py` (the cap and one call of `retry_after`), `src/devops_cli/roadmap/failure.py` (the urgent classes and the short wait), `src/devops_cli/lang/en/messages.py` (two texts). The call of `retry_after` in `devops roadmap explain` is the same function and needs no code change.
- Cost: a P0 or P1 item that a provider error holds is tried again every refine round (7 minutes by default) instead of every hour, so a long provider outage costs about 8 failed calls an hour for each item it holds, against 1 today. The calls are bounded by the interval of the refine row and by the hourly GitHub budget.
- GitHub requests: none new. The cap and the wait read the same listing and the same comments.
- Risk: a P0 or P1 item on which another bot answers each refine comment can carry more event lines than before. The round posts a comment only on a changed result (`roadmap-refine/comments`), and the store refuses a repeat comment, so the number of lines follows the number of distinct results.
- The change fits one pull request and builds parts 1 and 2 of #9819. Part 3 and the third acceptance criterion go to #9899. The implement pull request of this change names #9819 as built for parts 1 and 2 and names #9899 for part 3.

## Feasibility

Read on `origin/main` on 2026-12-14:

- `_comment_cap` counts every comment that holds `CONST_ROADMAP_REFINE_COMMENT_MARKER` in the window (`src/devops_cli/roadmap/refine/refine.py:4410-4435`), and the window is 2 comments in 24 hours (`src/devops_cli/config/constants.py:3912-3913`). Its own test writes event lines only (`tests/roadmap/refine/test_roadmap_refine_comment_cap.py:46-50`), and the refine comments of P0 #9624 in the issue body are event lines with no question. So the cap holds an item that asks a person nothing.
- `_failed_lately` adds `retry_after(klass)` to `refine.failed_at` (`src/devops_cli/roadmap/refine/refine.py:4459`), and `RETRY_AFTER` gives `provider`, `ci_infra`, `plan_defect` and `spend_limit` 1 hour and `parser` and `plan_unreadable` 6 hours (`src/devops_cli/roadmap/failure.py:203-213`). `retry_after` reads no Priority.
- `CONST_ROADMAP_URGENT_PRIORITIES` holds `P0-Critical`, `P0` and `P1-High` (`src/devops_cli/config/constants.py:4532-4534`). The refine row is due every 7 minutes by default (`docs/CLUSTER.md:70`), so a 5-minute wait is shorter than one round.
- An owner-question frame is a comment that holds `<!-- owner-question:<hash> -->`, and a link to the question of another item opens `The owner question of this item is on #<n>:` (`src/devops_cli/roadmap/owner_question.py:30-36`, `:90-104`). A status or wait comment is the event line of `step_comment` (`src/devops_cli/roadmap/refine/refine.py:2914-2918`, `src/devops_cli/lang/en/messages.py:3062-3079`). So a comment that asks a person a question is decidable offline, with no model call.
- Part 3 has no data to group, read on 2026-12-14. The `refine_judge` result line holds `round`, the count `findings` and `body_hash`, and no finding text (`src/devops_cli/roadmap/refine/refine_judge.py:165-182`, `docs/roadmap/job-success.md:31`). Loki holds 162 `refine_judge` lines with `result=refused` and 226 with `result=approved` for this repository in 14 days. The text of a finding is stored as `refine.judge_findings` of the item record only while the refusal is open (`docs/roadmap/refine.md:155-156`): 215 open and 400 closed issues hold 0 non-empty `refine.judge_findings`. The `Last error:` report line is not in Loki. So the refusals cannot be grouped by finding from any source today, and a fix of the largest group would be a guess. Per `AGENTS.md` rule 2 this change writes no compensating code and returns part 3 with this evidence.
- The follow-up of part 3 is #9899: it names the first finding on each `refine_judge` refusal line, so that Loki counts the refusals by finding, and then groups and fixes the largest group. It states the check of the third acceptance criterion: the refusal rate is the `refine_judge` lines with `result=refused` divided by all `refine_judge` lines, from Loki over 14 days. The baseline is 37.5% in #9819 and 41.8% on 2026-12-14 (162 of 388).

## Existing Tool Considered

`tenacity` (Apache-2.0) is the tool of the alternatives check of the issue, with the verdict `in-use`: the repository already uses it. It covers a wait policy for each exception class, and it lacks the comment cap and the finding of each judge refusal. The wait of this change is not a retry inside one process: refine records `refine.failed_at` and `refine.failed_class` on the item, and a later round reads them (`src/devops_cli/roadmap/refine/refine.py:4445-4460`). A `wait_fixed` of tenacity applies to the calls of one process, as `src/devops_cli/github/rate_limiter.py:1924` shows, so it cannot carry a wait across two rounds and a Service restart. The change therefore keeps the table of `failure.py` and adds one entry to it and one predicate: about 10k tokens and 2 hours, against the estimate of the proposal of the item for the three waits (15k tokens and 3 hours). The change deletes no module and no helper.  It replaces the unconditional count of `_comment_cap` (`src/devops_cli/roadmap/refine/refine.py:4421-4425`) and the class-only call of `retry_after` (`:4459`).
