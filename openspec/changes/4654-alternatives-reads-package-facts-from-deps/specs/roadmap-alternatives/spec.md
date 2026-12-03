## MODIFIED Requirements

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

### Requirement: The job sets whether a tool is maintained
The job SHALL set `maintained` from the facts that a tool read, and the model SHALL NOT write it. A tool SHALL be maintained when its repository is not archived and its last push is within 12 months, or, for a package whose repository no tool read, when the deps.dev publish date of its default version is within 12 months.

#### Scenario: An archived repository
- **WHEN** the reply names a covering tool whose repository the repository read shows as archived
- **THEN** the check records the tool as not maintained

#### Scenario: A repository that is quiet for two years
- **WHEN** the reply names a covering tool whose repository read gives a last push two years ago
- **THEN** the check records the tool as not maintained

#### Scenario: A package with no repository read
- **WHEN** `deps_dev_package` returns a publish date within 12 months and no repository read gives a last push
- **THEN** the check records the tool as maintained

### Requirement: A dry run makes no request
`devops roadmap alternatives --dry-run` SHALL make no request, and SHALL print the requests a run makes, with the exact `gh` command of each GitHub request, the URL of the request of the first configured search provider and the URL of each deps.dev package request and version request.

#### Scenario: A dry run
- **WHEN** the command `devops roadmap alternatives --dry-run` runs
- **THEN** it exits 0 after it makes no GitHub, model, search or deps.dev request, and its output lists `api.deps.dev/v3/systems/<system>/packages/<package>` and `api.deps.dev/v3/systems/<system>/packages/<package>/versions/<version>`
