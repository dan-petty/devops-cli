# Proposal: #5509

## Why

Intake compares a candidate with the items and with the issues closed as not planned. An item that
someone filed before its fix landed gets placed, researched and staged again, and a flagged
possible duplicate can wait with no limit (#5509, tracker #5482 Phase 5).

## What Changes

- Intake adds the issues closed as completed and the pull requests merged in the last 90 days to the
  candidates of the duplicate search, with the same embeddings. The two reads `fixed_before(since)`
  and `pull_paths(number)` join `IntakeReads`. The GitHub store answers the first from the listing
  that it already reads, so it adds no request.
- A match that the model names as the same change writes the flag `intake.duplicate_of` (number and
  time, as JSON) in the same write as the Priority. A pull request flags only when it changed a path
  that the candidate names. An issue flags with no path check. Intake never closes or drops an item.
- The stage job leaves a flagged item out for 7 days (`LeftOutKind.FLAGGED`). A person who names
  the item with `--item` overrules the hold.
- After the hold, `devops roadmap inbox` lists the item as `duplicate_flag` while it holds no plan.
  Under the owner direction of 2026-12-03, an agent reviews the flag: the line asks no person.

## Capabilities

- Modified: `roadmap-intake-duplicates`, `roadmap-inbox`, `roadmap-stage/job` (new requirements).

## Impact

The flag adds one key to the job record of an item. The inbox gets a new uncounted kind, so the
inbox gauge keeps its 56 series. The group due mark of the issue is out of scope: #4813 is closed
as not planned. The live proof (new items of 7 days and a replay of 10 items closed as completed)
runs after the release, and an agent runs it.

## Feasibility

Checked on the code of origin/main: `_compared` admits items and issues closed as not planned, so
neither a completed issue that is no item nor a pull request was a candidate. `IssueRecord` holds
`merged_at` and `closed_at`, and `listing()` of the GitHub store reads pull requests. No
`intake.duplicate_of` key existed. The issue text says that #4113 stays the stage check, but #4113
is closed as not planned. The line in the issue body is corrected in the same change.

## Existing Tool Considered

`duplicate_eval.py` and the embeddings index cover the match, and `GET /pulls/{n}/files` covers the
paths. No open tool covers a fixed-before search over the issues and pull requests of one
repository. Cost: about 300,000 tokens and 0.75 agent-day.
