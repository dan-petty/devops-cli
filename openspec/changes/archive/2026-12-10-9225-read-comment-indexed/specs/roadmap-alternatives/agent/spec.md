## MODIFIED Requirements

### Requirement: Read a job comment in full
The alternatives check SHALL offer the `read_comment` tool only when the request names it, which is when it lists older comments by index or leaves some out. The tool SHALL return the whole text of a job comment when given its number.

#### Scenario: Model reads an indexed job comment
- **WHEN** the model calls `read_comment` with the number of an older job comment
- **THEN** the tool returns the whole text of that comment.

#### Scenario: Comments that fit whole
- **WHEN** every job comment of the item fits whole in the request
- **THEN** the request has no note about `read_comment` and the tools of the run hold no `read_comment`.

#### Scenario: Older comments are indexed
- **WHEN** older job comments are index lines in the request
- **THEN** the request names `read_comment` and the tools of the run hold it.
