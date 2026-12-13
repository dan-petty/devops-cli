## ADDED Requirements

### Requirement: The client comment gives its page as its url
The client `IssueComment` of `devops_cli.github.client` SHALL keep the GitHub `html_url` of a comment in its field `html_url` and SHALL give it as `url`. It SHALL NOT keep the API address that GitHub sends as `url`. A comment with no `html_url` SHALL give `url` None.

#### Scenario: A comment listing with the API address and the page
- **WHEN** the test `test_each_comment_of_an_issue_gives_its_page_as_its_url` reads two comments through `GitHubClient.list_issue_comments`, and each comment holds its API address as `url` and its page as `html_url`
- **THEN** each `IssueComment` holds the page of its comment in `html_url` and in `url`

#### Scenario: A comment with no page
- **WHEN** the test `test_an_issue_comment_with_no_page_gives_no_url` builds a client `IssueComment` from an id, a body and an author, as `Target.create_comment` does, and validates a payload with `url` and no `html_url`
- **THEN** validation passes, and both records hold None in `html_url` and in `url`

### Requirement: The writer gives the page of the matched client comment
`write_job_comment` SHALL read the page of a matched comment as `url` on the store `IssueComment` and on the client `IssueComment`, with no fallback. When a matched comment stops the write, the writer SHALL give the page of that comment to `make_result`.

#### Scenario: Each write that a client comment stops
- **WHEN** the test `test_a_write_over_a_client_comment_gives_the_page_of_the_matched_comment` calls `write_job_comment` over one client comment that GitHub lists with its page, in 4 cases
- **AND** the 2 STATE cases are an equal comment and a repeat of the text of another login
- **AND** the 2 EVENT cases are an event with the same facts and an event with other facts and the same text
- **THEN** each call writes no comment and gives `make_result` the page of the client comment and False
