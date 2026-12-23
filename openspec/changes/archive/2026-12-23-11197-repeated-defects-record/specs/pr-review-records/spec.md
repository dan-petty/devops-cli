## MODIFIED Requirements

### Requirement: One comment for each head
The writer SHALL keep one comment for each head SHA of one login. The comment SHALL hold one record for each lens, with the newest record first. A record of another lens SHALL edit the comment and keep the records that it holds. A record equal to an existing entry SHALL skip the write only when it is already the newest record of the comment; otherwise the writer SHALL move it to the front as the newest record. Writers on one host SHALL take turns.

#### Scenario: Repeat record write
- **WHEN** `devops pr review-record 42 --head <sha1> --verdict clean --lens devsecops` runs twice from the same login
- **THEN** only one `POST` is sent to the comments endpoint and no `PATCH` is sent

#### Scenario: Repeated defects record after another lens
- **WHEN** one login records `defects` for `qa`, `clean` for `auditor`, and `defects` for `qa` on the same head
- **THEN** the second `qa` `defects` write edits the comment to move `qa` to the front with the newest time, a back-to-back repeat sends no second write, and `_judge_defects` reports `open`

#### Scenario: Second lens on the same head
- **WHEN** `record_pr_review` runs for `<sha1>` with the lens `qa` and then with the lens `auditor` from the same login
- **THEN** one `POST` and one `PATCH` are sent, and `read_pr_review_records` returns the clean lenses `auditor` and `qa`

#### Scenario: Writers at the same time
- **WHEN** one login records each of the six lenses for `<sha1>` at the same time
- **THEN** the pull request holds one comment, and that comment holds six records
