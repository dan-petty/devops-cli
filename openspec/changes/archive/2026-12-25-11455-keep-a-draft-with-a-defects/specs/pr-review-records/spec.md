# Spec Delta

## ADDED Requirements

### Requirement: Only a trusted account gives a record
The record reader SHALL take a review record only from a comment whose author has write access (`author_association` is `OWNER`, `MEMBER` or `COLLABORATOR`) or is the bot of the Service App. A hidden line that the reader cannot parse SHALL give no record and SHALL raise no error.

#### Scenario: a record of an outside account
- **WHEN** a comment with the `author_association` `NONE` holds a `clean` record of the lens `devsecops` for the head, and a comment of the owner holds a `clean` record of the lens `qa`
- **THEN** `read_pr_review_records` returns the clean lens `qa` only, and `devops pr merge-check` fails the criterion `review_lenses`

#### Scenario: a line that cannot be parsed
- **WHEN** a comment holds a hidden record line with an integer of 5,000 digits, and a second line with a good record
- **THEN** `parse_review_records` returns the good record only
