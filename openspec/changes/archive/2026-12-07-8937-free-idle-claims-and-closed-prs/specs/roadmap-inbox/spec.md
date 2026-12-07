# Delta Specification: roadmap-inbox (#8937)

## MODIFIED Requirements

### Requirement: Old claims are shown, never removed
A claim SHALL be old when its issue and every open pull request whose head branch names the issue (`<type>/<issue>-<slug>`) have not changed for `CONST_ROADMAP_INBOX_CLAIM_DAYS` days. The inbox SHALL write nothing, so the inbox command itself removes no claim (idle `owner/agent` claim release is performed separately by the `recover` step).

#### Scenario: A pull request keeps a claim young
- **WHEN** an item holds `owner/agent` and its issue is 10 days old, and the pull request `feat/7-x` changed 1 day ago
- **THEN** the inbox lists no old claim for the item

#### Scenario: An idle claim
- **WHEN** an item holds `owner/human` and neither its issue nor any pull request changed for 8 days
- **THEN** the inbox lists the claim with an age of 8 days
