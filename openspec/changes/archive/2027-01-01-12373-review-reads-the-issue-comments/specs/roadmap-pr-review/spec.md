# Spec Delta

## ADDED Requirements

### Requirement: The reviewers get the comments of persons on the issue
The step SHALL give the two reviewers, in `comments`, the comments that persons with write access wrote on the issue, oldest first, each with its author and its time. It SHALL leave out a comment of another account and a comment of a job of the Service. When the comments have more than 8,000 tokens, the newest comments that fit SHALL stay whole, and each older comment SHALL get one line with its first words. The request for an issue with no such comment SHALL hold no key `comments`.

#### Scenario: A correction on the issue
- **WHEN** a person with write access corrects the work in a comment on the issue before the review of a head
- **THEN** the request of each of the two reviewers holds the text of that comment

#### Scenario: A comment of another account
- **WHEN** an account with no write access writes on the issue
- **THEN** no request holds the text of that comment
