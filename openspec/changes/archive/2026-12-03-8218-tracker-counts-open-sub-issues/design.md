# Design

## Decisions

- **Read `completed` from the same payload.** `IssueRecord.sub_issues_completed` uses `AliasPath("sub_issues_summary", "completed")` and defaults to 0. `Item` copies it. The open count is `sub_issues - sub_issues_completed`; the tracker test needs only a comparison, so no third field is stored.
- **Keep `sub_issues` as the total.** `intake.py` reads it to see that an issue has children (a tracker is never the original of a candidate, and a new item joins an issue with no children). `listing_snapshot.merged` and `GitHubRoadmapStore.add_sub_issue` move it by one. A new child is open, so those moves keep the open count right.
- **An old snapshot needs no migration.** `LISTING_SCHEMA_KEY` hashes `IssueRecord.model_json_schema()`. The new field changes the hash, so the next run reads the listing in full and writes a snapshot with the field. A record without the field would default to 0, which gives the old result (the total), so even a read of old data is safe.
- **Refine and stage keep one test.** Both read `Item.is_tracker`, so both give one answer.

## Rejected alternatives

- **A count of open sub-issues through the sub-issues endpoint per item.** It costs one request per parent on each listing. The summary already holds the number.
- **Change `sub_issues` to the open count.** `intake.py` and the snapshot read it as the total and would see a parent with only closed children as a leaf. A closed child is still a child for the shortlist of intake.
- **A spec-free fix.** The stage and refine specs say "sub-issues count is above zero", so they change.
