## MODIFIED Requirements

### Requirement: Prepare writes named issues with comments
The `prepare` phase SHALL write each issue that the item body names to `work/github/issues/<number>.json` before the agent phase starts. Only for an item whose author `trust.is_trusted` accepts, the file SHALL hold the title, the body and all comments that `trust.trusted_replies` keeps without cutting or limiting their count. For another item the file SHALL hold a null `title`, a null `body`, no comment and a `note` with one fixed line, and `prepare` SHALL NOT read the comments of that item.

#### Scenario: Two named issues
- **WHEN** a test runs `prepare` for an item whose body names #12 and #34, both of a person with write access, with a fake GitHub client that returns one comment of that person on #12
- **THEN** `work/github/issues/12.json` holds the state, title, labels, body and that comment, and `work/github/issues/34.json` exists

#### Scenario: A comment of an account with no write access
- **WHEN** the body names #12, an issue of a person with write access that holds one comment of a collaborator and one comment of an account with the association `NONE`
- **THEN** `work/github/issues/12.json` holds the comment of the collaborator and not the other comment

#### Scenario: An issue of an account with no write access
- **WHEN** the body names #12, an issue whose author has the association `NONE`, with a title, a body, a label and one comment
- **THEN** `work/github/issues/12.json` holds the number, the state, the label, a null `title`, a null `body`, no comment and the `note` "An account with no write access opened this item. Its title, its body and its comments are left out.", and `prepare` sends no request for the comments of #12

#### Scenario: A pull request of a bot
- **WHEN** the body names #56, a pull request whose author has the association `CONTRIBUTOR` and the login of the Service App's bot, `github-actions[bot]` or `dependabot[bot]`, with a comment of the Service App's bot and a comment of `github-actions[bot]`
- **THEN** `work/github/issues/56.json` holds the title and only the comment of the Service App's bot for the first two logins, and a null `title` and no comment for the third
