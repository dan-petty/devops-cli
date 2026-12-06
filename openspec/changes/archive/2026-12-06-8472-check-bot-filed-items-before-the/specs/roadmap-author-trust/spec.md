## MODIFIED Requirements

### Requirement: A job trusts an author with write access or a bot with an exact login
The refine, stage, implement and alternatives jobs SHALL take an item only when its `author_association` is OWNER, MEMBER or COLLABORATOR, or its author login is equal to `service.github_app.bot_login` or to `github-actions[bot]`. A job SHALL NOT trust any other bot, or any other account.

#### Scenario: An item of the Service App
- **WHEN** an item's author login is `devops-cli-service[bot]` with the association CONTRIBUTOR, and `service.github_app.slug` is `devops-cli-service`
- **THEN** a refine round and the alternatives job take the item, and the stage and implement jobs take it once refine's review approved it

#### Scenario: An item of github-actions
- **WHEN** an item's author login is `github-actions[bot]` with the association CONTRIBUTOR
- **THEN** a refine round and the alternatives job take the item, and the stage and implement jobs take it once refine's review approved it

#### Scenario: An item of another bot or of an outside account
- **WHEN** an item's author login is `dependabot[bot]`, or an account with the association NONE opened it
- **THEN** no job takes the item, and the reason of each job names the author and the association

### Requirement: An item of a bot needs the approval of refine's review
The stage and implement jobs SHALL take an item whose author is a bot only when its job record holds `refine.judge` `approved`. The body of the item SHALL also hash as `refine.body_hash` and `refine.section_hash` record, outside the section of refine and in it. An item of a person SHALL need no approval. The reason of a job that leaves out such an item SHALL say that no review approved its body as it is now. The alternatives job SHALL take such an item with no approval.

#### Scenario: A bot item with no approval
- **WHEN** a Ready item of the Service App has no `refine.judge` in its job record
- **THEN** the stage and implement jobs leave it out with the reason that no review approved it, and the alternatives job checks it

#### Scenario: A bot item with a refusal
- **WHEN** a Ready item of `github-actions[bot]` holds `refine.judge` `refused`
- **THEN** the stage and implement jobs leave it out, and the alternatives job checks it

#### Scenario: A bot item with an approval
- **WHEN** a Ready item of the Service App holds `refine.judge` `approved`, and its body hashes as the record holds
- **THEN** the stage and implement jobs take it, and the alternatives job checks it

#### Scenario: A bot item whose body changed after the review
- **WHEN** a Ready item of the Service App holds `refine.judge` `approved`, and a person edited its body, in the section of refine or outside it
- **THEN** the stage and implement jobs leave it out, the reason says that no review approved its body as it is now, and the alternatives job checks it

#### Scenario: A hash that no review wrote
- **WHEN** a round records the hashes of a body with no review, because the body is too big to refine or the model failed on it twice
- **THEN** the round clears `refine.judge`, and the stage and implement jobs take no such item as approved

#### Scenario: An item of a person
- **WHEN** a Ready item of the owner has no `refine.judge`
- **THEN** the stage and implement jobs take it
