# Proposal: #11916

## Why

The daily review of the brain judges the entries that wait for an approval first (#11723). A call with no valid reply counts as the worst cost, about 0.033 USD, and the cap of a day is 0.10 USD. So 3 waiting entries that never get a valid reply use up each day, and no other class gets a call. A waiting entry has no end date, so the review stands still for good (#11916).

## What Changes

- A case whose last call gave no valid reply waits behind the other cases of all classes. It gets the slots, the requests to GitHub and the spend that these leave.
- A class ends after its first failed try of a run, and its other cases come after the last class. So many new entries with no valid reply on one day leave a call for the later classes.
- The failed cases take turns: the case with the oldest try comes first.
- A valid reply clears the failed try. A new text of an entry is a new case with no failed try.
- The run record of the review keeps the ids of the failed cases for the next run, in mode `plan` too.
- The line `brain_review_run` counts these cases by class in `failed`.
- New tests hold 6 faults that the tests of #11863 did not find. The code has none of these faults.

## Capabilities

### Modified Capabilities

- `project-brain/review`: the place of a case with a failed try, the end of a class after such a try, the field `failed` of the run record, and the count of the run line.

## Impact

`roadmap.brain.mode` stays `plan`. The change adds a field to the run record of the review, which each run writes already, and no key. The record holds ids only, no text of an entry. The rules of the store users do not change: the daily run writes it as the user `brain`, and no user of an agent can write it. The cap of 0.10 USD a day and the 50 cases of a run do not change.

Fits one pull request: yes.

## Feasibility

**Premise verdict:** holds. At the base commit, a test with 3 entries that get no valid reply, a good entry, a due entry and a topic gives a verdict for the good entry only, on two days in a row.

The store held no failed try before. The spend of a day is in the memory of the run, and the run record of the review held the result, the mode and the time.

## Existing Tool Considered

The change uses the run record of `brain_audit` with its `WATCH` write and its TTL of 45 days, and the ids of the cases, which hold the revs of their entries. A retry library, such as `tenacity`, tries a call again in one process and does not order the work of the next day.
