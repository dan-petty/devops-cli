## MODIFIED Requirements

### Requirement: The repair runs as the phases prepare, agent and publish
With `--confirm`, `devops roadmap step fix-checks` SHALL take `--phase prepare|agent|publish` and `--work` (#8540). In a runner, `--confirm` with no `--phase` or with `--phase all` SHALL exit 2 with a parser usage error. `prepare` SHALL judge the round and clone with git and GitHub calls only, and leave no credential in `work/`. The agent phase SHALL make no GitHub call. `publish` SHALL check the claim, publish the patch, and write the record and the comment of the round.

#### Scenario: The three phases on a run folder
- **WHEN** `prepare`, `agent` and `publish` run one after the other on one run folder for a failed check
- **THEN** the agent phase sends no request, and `publish` returns `repaired` with the new head and records the repair

#### Scenario: A round that prepare ends
- **WHEN** the item holds an owner label
- **THEN** `prepare` gives the report `stopped` and writes no inputs, the agent phase writes nothing, and `publish` gives no second report

#### Scenario: A wait or a ready mark that prepare ends
- **WHEN** `prepare` waits on a CI infrastructure failure, or marks a green draft ready, in separate phases
- **THEN** `prepare` gives the report `wait` or `ready`, and `publish` gives no second report, posts no second comment and marks nothing again

#### Scenario: A state that says ended while a step is due
- **WHEN** the state file says that the round ended, and the round has a repair or a ready mark due
- **THEN** `publish` raises `PhaseOutputError` and pushes nothing

#### Scenario: Prepare on a hostile branch
- **WHEN** `prepare` runs on a head branch with a build hook
- **THEN** it starts only git, and gh for the log of the failed run, and its clone holds no token, no credential helper and no extra header

#### Scenario: The workflow files of the plan
- **WHEN** a code span of the merged `tasks.md` of the item names `.github/workflows/ci.yml`
- **THEN** `publish` reads that file from the merged plan on the default branch, and lets the patch change it and no other workflow file

#### Scenario: A phase of a repair with no run folder
- **WHEN** the command runs `--phase agent` or `--phase publish` with `--confirm` and no `--work`
- **THEN** the command exits 1

### Requirement: Publish builds the target of its push from GitHub
`publish` SHALL check the state of `prepare` against the live pull request: the repository, the pull request, the head branch, the item and the judged head. It SHALL push to the live head branch of the repository on GitHub with a lease on the judged head, as the bot, with the workflow files that it reads from the merged plan. The state file SHALL name no URL. `publish` SHALL take the check from the failed checks of the judged head.

#### Scenario: A state file with another branch between separate phases
- **WHEN** the state file names a head branch other than the head branch of the pull request
- **THEN** `publish` returns `stopped` and pushes nothing

#### Scenario: A fixer that rewrites the origin of the clone
- **WHEN** an agent sets `remote.origin.url` of the clone to another repository
- **THEN** `publish` fetches from and pushes to the repository on GitHub, and no git call names the other repository

#### Scenario: A clone with another origin
- **WHEN** `prepare` makes its clone
- **THEN** it clones the repository on GitHub into the run folder, and the step reads the origin of no other clone

#### Scenario: A separate publish with another origin
- **WHEN** the state file names a URL
- **THEN** `publish` raises `PhaseOutputError` and pushes nothing

#### Scenario: A check that the state file forges
- **WHEN** the state file names a check that is no failed check of the judged head
- **THEN** `publish` returns `skipped` and pushes nothing

#### Scenario: A hostile name of a check
- **WHEN** the failed check has a name with a newline, a handle and a link
- **THEN** the commit message holds the name on one line, and the comment shows the handle and the link in code spans

#### Scenario: A state file that is not the state of prepare
- **WHEN** the state file is a link to `/proc/self/environ`, holds a key outside its model or text that is not JSON, or names another pull request
- **THEN** `publish` raises `PhaseOutputError`, pushes nothing, and its message holds no text of the file

#### Scenario: Confirmed phase without phase flag in a runner exits 2
- **WHEN** `roadmap.implement.in_runner` is true and `devops roadmap step fix-checks --pull 42 --confirm` runs with no `--phase`
- **THEN** the command writes a parser usage error, exits 2, and runs no phase
