# roadmap-stage/context Specification

## Purpose
What the stage context gives the planner beside the issue: the open pull requests that overlap the plan, the Dependencies rule, the other senders of a metric, the failure taxonomy, and the facts of the runner and the repository.

## Requirements

### Requirement: The stage context lists an overlapping pull request
The stage context builder SHALL list each open pull request that changes a path that the item body cites, with its number, title, state and the shared paths. For a pull request whose author `trust.is_trusted` does not accept, or whose author GitHub does not give, a fixed text SHALL stand for the title. The read of the open pull requests SHALL get the author of each in the same request, and only an author of the type `Bot` SHALL count as a bot.

#### Scenario: A fake pull request changes a cited path
- **WHEN** A test gives the builder a fake client that holds pull request 3173 of a person with write access, which changes `docs/TELEMETRY.md`, and an item body that cites `docs/TELEMETRY.md`.
- **THEN** The context holds one entry with number 3173, its title, its state and `docs/TELEMETRY.md`.

#### Scenario: A fake pull request changes a path that no item body cites
- **WHEN** A test gives the builder a fake client that holds pull request 3173, which changes `docs/TELEMETRY.md`, and an item body that cites only `src/devops_cli/roadmap/stage/stage.py`.
- **THEN** The context holds no overlap entry.

#### Scenario: A pull request of an account with no write access
- **WHEN** A test gives the builder a fake client that holds pull request 9, a plan pull request whose author has the association `NONE`, which changes `src/app.py`, and an item body that cites `src/app.py`.
- **THEN** The context entry holds number 9, the state, the plan mark, `src/app.py` and the text `(title left out: an account with no write access opened the item)` in place of the title.

#### Scenario: A pull request with no author
- **WHEN** A test gives the builder a fake client that holds one pull request with no author fields and one pull request with the association `NONE` and no author.
- **THEN** Each pull request holds the fixed text in place of its title.

#### Scenario: The author type of a bot
- **WHEN** A test gives the builder a fake client that holds a plan pull request whose author has the association `CONTRIBUTOR`, and the author is of the type `Bot` with the login of the Service App or `github-actions`, of the type `Bot` with another login, or of the type `User` with the login of one of the two bots.
- **THEN** The pull request holds its title for the two bots, and the fixed text for each other author, and each holds the plan mark.

#### Scenario: The author comes in the same request
- **WHEN** A test gives the builder a fake client that holds one open pull request.
- **THEN** The builder makes one request, and that request asks for `authorAssociation` and for the type and the login of the author.

### Requirement: A plan pull request carries a plan mark
The stage context builder SHALL mark an open pull request whose title has the type `docs(spec)` or legacy `docs(openspec)` as a plan pull request.

#### Scenario: A plan pull request overlaps a cited path
- **WHEN** A test gives the builder a fake client that holds pull request 3252, titled `docs(spec): plan #3252 stage context`, which changes `src/devops_cli/roadmap/stage/stage_overlap.py`, and an item body that cites that path.
- **THEN** The context entry holds the number, the title, the state, the plan mark and `src/devops_cli/roadmap/stage/stage_overlap.py`.

#### Scenario: A pull request that is no plan carries no mark
- **WHEN** A test gives the builder a fake client that holds pull request 3253, titled `feat(roadmap): stage context`, which changes `src/devops_cli/roadmap/stage/stage.py`, and an item body that cites that path.
- **THEN** The context entry holds the number and no plan mark.

### Requirement: The overlap read costs a stated number of GitHub requests
The stage context builder SHALL read the open pull requests and their files in one GraphQL request for each 100 open pull requests, and SHALL state that count in the comment of the staged item.

#### Scenario: 150 open pull requests cost two requests
- **WHEN** A test gives the builder a fake client and 150 open pull requests.
- **THEN** The fake client records two GraphQL requests and no other request.

### Requirement: A closed plan is no dependency
The stage job SHALL ignore the plan of a closed item when it finds a dependency or an overlapping create path. The stage job SHALL ignore the plan of an archived change in the same way.

#### Scenario: A closed item's plan names the same path
- **WHEN** a closed item's active change folder on the default branch lists the cited path as `(new)`
- **THEN** the stage job records no dependency on that item, and the check accepts a reply that lists the path in `creates`

#### Scenario: An archived change names the path
- **WHEN** the change folder of an open item is archived on the default branch, and it lists the cited path as `(new)`
- **THEN** the stage job records no dependency on that item, and the check accepts a reply that lists the path in `creates`

### Requirement: The plan-state comment reads as made at its last edit
The jobs SHALL give their model the plan-state comment of a plan pull request at the place and the time of its last edit, because the jobs edit it in place. Every other comment SHALL keep the place and the time of its creation. The label of a comment in the index SHALL skip each hidden line, such as a marker or a key line, and SHALL show the first line of text.

#### Scenario: An edited state comment comes after an older comment
- **WHEN** a state comment made before a comment of a person was edited after it
- **THEN** the state comment comes after the comment of the person, at the time of its edit

#### Scenario: The label of a comment with a key line
- **WHEN** a comment starts with the marker of the stage job and the key line of a state comment
- **THEN** the label in the index is the first line of text after them
