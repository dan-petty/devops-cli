# Design

## Decisions

- **Same judge, more entries.** The fixed-before entries join `_comparison`, so the shortlist, the
  model request and the check of the named number are the ones of the existing duplicate verdict.
  An entry that is an item already keeps its entry, so a done item still gives the regression
  reference of #1985.
- **Path rule in code.** The model names the same change. Code then reads the paths of the named
  pull request (one `pulls/{n}/files` listing for a named number only) and flags when the title or
  body of the candidate names one of them. A pull request with no shared path stays a possible
  duplicate with a note and no flag.
- **Flag as a record.** `intake.duplicate_of` holds `{number, time}` as JSON, like `stage.pending`.
  A re-read of the same candidate keeps the first time, so the hold does not restart.
- **Hold in the selector.** `_Judge._flagged` leaves the item out while the flag is younger than
  7 days. A person who names the item overrules it, as for the recorded split.
- **Inbox kind for an agent.** `duplicate_flag` is listed after the hold, while the item holds no
  `stage.pr`. It is no counted kind.

## Rejected alternatives

- **Match on the path alone.** A shared path with no verdict of the model flags unrelated fixes.
- **Close the flagged item.** The owner rule on duplicates forbids it: the job never closes.
- **A new request for the merged pull requests.** The listing of the store holds them already.
