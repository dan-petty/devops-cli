## ADDED Requirements

### Requirement: The alternatives check offers no comment read tool
The alternatives check SHALL offer no tool that reads a comment of the item. The tools of its run SHALL NOT hold `read_comment`, and the request SHALL NOT hold a `note` key.

#### Scenario: Older job comments are index lines
- **WHEN** the job comments of the item exceed the token room of the alternatives request, so that the older ones are index lines
- **THEN** the request has no `note` key and the tools of the run hold no `read_comment`

#### Scenario: The other tools of the run
- **WHEN** the tools of an alternatives run are listed
- **THEN** the names hold `search_web`, `deps_dev_package` and `read_adr`, and `github_repository` when the run has a store

## MODIFIED Requirements

### Requirement: Comment window for alternatives
The alternatives request SHALL show the newest comments whole and SHALL give one index line for each older comment.

#### Scenario: Comments exceed token room
- **WHEN** the comments of the item exceed the token room of the alternatives request
- **THEN** the newest comment is whole and each older comment has an index line

## REMOVED Requirements

### Requirement: Read a job comment in full
**Reason**: The alternatives check never called the tool: 0 calls in 617 alternatives runs and 3,656 requests in the 7 days to 2026-12-09, which the merged pull request #9280 that made the offer conditional recorded, and 0 calls in the 7 days to 2026-12-19, which the alert `RoadmapServiceToolUnused` reports (#10780). A run that offers the tool sends its counter series with the value 0, so the unused-tool alert fires for a tool that no run calls.
**Migration**: The requirement "Comment window for alternatives" holds the index of the older job comments, and the requirement "The alternatives check offers no comment read tool" holds the tools of the check. No row of the Service holds a tool `read_comment` after this change: the MCP registry `src/devops_cli/roadmap/tools.py` holds no such name since the change #8435 (merged), and the alternatives row held the last one.
