## MODIFIED Requirements

### Requirement: A client lists the ids of its own entries and proposals
`devops brain list --own-ids` SHALL give each entry and each pending proposal of the client of the token, in the scopes of the repository of the call, in one answer with the deny records. A row SHALL hold only `identifier`, `scope`, `rev`, `state`, `adapter`, `repository` and `harness`, and an identifier that is no entry id SHALL have no row. The visibility of the session SHALL NOT change the rows. A repository that the brain does not serve SHALL give an error.

#### Scenario: Session of a public repository
- **WHEN** the client has private entries of two repositories, an entry of `brain add` and a pending note, and a public session asks for its ids
- **THEN** the answer holds one row for each, tells them apart by `adapter`, `repository` and `harness`, and holds no word of a title, a body or a link

#### Scenario: Another client
- **WHEN** a reader with the client `ws-2` asks for its ids
- **THEN** the answer holds no row of `ws-1`

#### Scenario: The other reads
- **WHEN** a public session runs `list`, `search`, `show` and `digest` before and after the client writes private notes
- **THEN** each read gives the same rows
