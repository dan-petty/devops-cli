## MODIFIED Requirements

### Requirement: The tool read_issue answers the state of an item
`read_issue(number, comment=0, start_line=1)` SHALL answer the state and the labels of an item, and for a closed item name the closing merged pull request or merge status. Only for an item whose author `trust.is_trusted` accepts, it SHALL answer the title, the first 1500 characters of the body, and the comments that `trust.trusted_replies` keeps in the `#6167` form without fixed count or length caps. For another item one fixed line SHALL stand in their place.

#### Scenario: An issue closed by a merged pull request
- **WHEN** `read_issue` reads a closed issue of a person with write access whose last closing commit is in a merged pull request
- **THEN** the answer holds the state, the title, the labels and the line "Closed by merged pull request #N."

#### Scenario: A closed pull request
- **WHEN** `read_issue` reads a closed pull request that did not merge
- **THEN** the answer says that the pull request closed with no merge

#### Scenario: Read an issue with five long comments
- **WHEN** `read_issue` reads an issue with five 5,000-character comments and a comment token budget that holds only the two newest comments
- **THEN** the answer holds the two newest comments whole, one index line for each of the other three with its number and first line, and no comment is cut to 600 characters

#### Scenario: A comment of an account with no write access
- **WHEN** `read_issue` reads an issue of a person with write access that holds one comment of a collaborator and one comment of an account with the association `NONE`
- **THEN** the answer holds the comment of the collaborator and not the other comment

#### Scenario: Comments of other accounts after the comment of a person
- **WHEN** an issue holds one comment of a person with write access and then three comments of an account with the association `NONE`
- **THEN** the answer holds the comment of the person, and the tool makes two requests

#### Scenario: An item of an account with no write access
- **WHEN** `read_issue` reads a closed issue whose author has the association `NONE`, and the issue holds a title, a body, a label and one comment
- **THEN** the answer holds the number, the state, the label, the line of the closing pull request and the line "An account with no write access opened this item. Its title, its body and its comments are left out.", it holds no title, no body and no comment, and the tool sends no request for the comments

#### Scenario: An item of a bot
- **WHEN** the author of an issue has the association `CONTRIBUTOR` and the login of the Service App's bot, `github-actions[bot]`, `dependabot[bot]` or a login that only starts with the login of the Service App's bot
- **THEN** the answer holds the title and the body for the first two logins, and the fixed line for the other two

#### Scenario: A comment of a bot
- **WHEN** an issue of a person with write access holds a comment of the Service App's bot, a comment of `github-actions[bot]` and a comment of a deleted account
- **THEN** the answer holds only the comment of the Service App's bot

## ADDED Requirements

### Requirement: Paged full comment read in read_issue
`read_issue(number, comment, start_line)` SHALL return one comment of another issue whole in pages when `comment` is greater than zero, naming the call that reads the next page until the last line.

#### Scenario: Read one long comment in pages
- **WHEN** `read_issue` reads a 5,000-character comment by its number with a page size of 1,000 characters from line 1 across subsequent `start_line` pages
- **THEN** each page holds the next part of that comment, and the pages join to the whole comment without missing characters
