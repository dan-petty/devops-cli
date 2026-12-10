# roadmap-alternatives/agent Specification

## Purpose
The request of one alternatives check: its item, its replies, the tools of the agent, the context window, and the job comments that it reads.

## Requirements

### Requirement: The agent finds facts with three tools only
The check of one item SHALL be one agent run with the tools `search_web`, `github_repository` and `deps_dev_package`. `search_web` SHALL run at most `CONST_ROADMAP_ALTERNATIVES_MAX_SEARCHES` searches of 5 results each, and the two fact tools SHALL make at most `CONST_ROADMAP_ALTERNATIVES_MAX_FACT_READS` reads together. A tool SHALL answer a failed read, or a read over its limit, as text. `pypi_package` MUST NOT exist, and no module of the roadmap package SHALL hold `pypi.org/pypi`.

#### Scenario: The search limit
- **WHEN** the model calls the web search tool four times for one item
- **THEN** three calls search and the fourth answers that the limit is reached

#### Scenario: CARGO and PYPI package facts
- **WHEN** `deps_dev_package` reads the package record of a package for its default version, and then the version record of that version, for the pair CARGO and serde and for the pair PYPI and httpx; the test calls `deps_dev_package` for the pair CARGO and serde and for the pair PYPI and httpx, with recorded deps.dev answers for the package and the version endpoints
- **THEN** the tool returns the latest version, the license and the publish date of each package

#### Scenario: A PyPI package that states its license in a field other than the SPDX expression
- **WHEN** the model calls `deps_dev_package` for the pair PYPI and httpx, and the version record of the default version holds the license MIT
- **THEN** the answer gives MIT as the license, and it says that the license is not stated when the version record holds no license entry

#### Scenario: A repository with no release
- **WHEN** the model calls the repository tool for a repository that has no release
- **THEN** the answer gives the license, the last push and the star count, and says that the repository has no release

#### Scenario: No PyPI JSON path remains
- **WHEN** the test runs the command `git grep -n pypi.org/pypi src/devops_cli/roadmap`
- **THEN** the command returns no line

### Requirement: The request holds the item and the replies
The request to the model SHALL hold the item's title, its body without the record block and without the job's block, and the budget. It SHALL also hold the comments of trusted authors after the job's last comment, or every comment of trusted authors when the job left none. A trusted author is a person with write access or the Service App's bot (`roadmap-author-trust`). A comment of any other account SHALL NOT reach the model. The prompt SHALL name the package systems of the repository.

#### Scenario: A request
- **WHEN** an item with a body, a job block and two comments after the job's last comment is checked
- **THEN** the request holds the title, the body without the block, the two comments in `replies`, and the budget of `CONST_ROADMAP_ALTERNATIVES_MAX_SEARCHES` searches and `CONST_ROADMAP_ALTERNATIVES_MAX_FACT_READS` fact reads

#### Scenario: A comment of an account that the jobs do not trust
- **WHEN** an account with the association NONE, `dependabot[bot]` and the owner comment on an item, and the first account also writes the marker of the job
- **THEN** the `replies` of the request hold the comment of the owner only

#### Scenario: Rust profile prompt
- **WHEN** the package systems come from the project profile of the clone, and the test renders the prompt with `alternatives_prompt` for a repository whose project profile holds CARGO
- **THEN** the prompt names CARGO and does not name PYPI

#### Scenario: A run with no clone
- **WHEN** the package systems come from the purl type of each package of the inventory, and the test calls `package_systems_of` with no clone and an inventory built by `read_inventory` from a store seeded with the purl `pkg:cargo/serde@1.0.0`
- **THEN** the systems hold CARGO and no PYPI

### Requirement: The check reads the context window of the alternatives task
The run of one item SHALL pass the context window of the `alternatives` task to the investigation, so that the window ends the tools of the run before the counts do.

#### Scenario: The window reaches the run
- **WHEN** an item is checked and the window of the `alternatives` task is 65536 tokens
- **THEN** the investigation gets the window 65536

### Requirement: Job comments in alternatives request
The alternatives request SHALL keep comments of other roadmap jobs in a separate `job_comments` list, labeled with the name of each job. It SHALL NOT put job comments in `replies`.

#### Scenario: An intake reason reaches the request
- **WHEN** the item has an intake reason comment and the alternatives request is built
- **THEN** the request holds the comment in `job_comments` with job `intake`.

#### Scenario: A person reply and a job comment on one item
- **WHEN** the item has one person reply and one intake reason comment
- **THEN** the `replies` list holds only the person reply and the `job_comments` list holds only the intake reason comment.

### Requirement: Comment window for alternatives
The alternatives request SHALL show the newest comments whole, SHALL give one index line for each older comment, and SHALL name `read_comment` when comments do not all fit.

#### Scenario: Comments exceed token room
- **WHEN** the comments of the item exceed the token room of the alternatives request
- **THEN** the newest comment is whole, each older comment has an index line, and the request names `read_comment`.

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
