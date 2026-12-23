# Proposal: #11191

## Why
Each reviewed pull request head gets two almost equal comments, one for each review lens (#11191). `record_pr_review` uses the comment key `<head>:<lens>`, and the merge check needs two lenses. In the last 800 issue comments of 2026-12-23, 34 of 37 reviewed heads had more than one record comment. In 28 of them the second comment came within 15 seconds.

## What Changes
- `devops pr review-record` writes one comment for each head and login. A record of a second lens edits that comment and keeps the other records.
- Each older record in the comment holds its own `recorded_at` time, copied from the `updated_at` that GitHub gave. The merge check orders the records by time.
- The reader keeps only the latest record of each login and lens on a head.
- A file lock lets the writers of one host take turns.

The change fits one pull request.

## Capabilities
- `pr-review-records`: one comment for each head and login, with one record for each lens.
- `pr-merge-readiness`: the scenario of the line `lenses:` names two logins, because one login has one current record for each lens.

## Impact
`JobComment` gets the optional field `merge`. Only `record_pr_review` sets it. `devops pr merge-check`, `devops pr check-readiness` and `devops pr merge` read the same `ReviewRecordsSummary` as before.

## Feasibility
Confirmed in `src/devops_cli/github/review_records.py` (the key `f"{normalized_head}:{lens.value}"`) and on pull request #11021, whose two comments differ only in the lens. No request is sent again: `is_safe_to_resend` excludes a REST `POST` (#9354).

## Existing Tool Considered
`filelock`, a dependency of the project, gives the lock. No tool keeps review verdicts for each lens and head (alternatives check of #9735). Estimated cost: about 40,000 tokens and 1 hour. The change deletes the single-record parser `parse_review_record`.
