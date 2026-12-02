# roadmap-stage/phases Specification

## Purpose
The phases `prepare`, `agent` and `publish` of the stage Job on one run folder. What each phase holds and decides, the stock `Coder` agent and its three checks, and the outputs that pass to `publish` as data. The checks of `publish` before its one push, and the default phase `all`, which runs the stage Job in one process.

## Requirements

### Requirement: The stage Job takes a phase and a run folder
`devops roadmap stage --job-item <n> --confirm` SHALL take `--phase prepare|agent|publish|all` and `--work <folder>`, with `all` as the default. A phase other than `all` SHALL need `--job-item`, `--confirm` and `--work`. The command SHALL refuse `--source` with `--phase agent` and with `--phase publish`.

#### Scenario: A phase with no run folder
- **WHEN** `devops roadmap stage --job-item 1 --confirm --phase agent` runs with no `--work`
- **THEN** the command exits 1, names `--work` and runs no phase

#### Scenario: A source for publish
- **WHEN** `devops roadmap stage --job-item 1 --confirm --phase publish --work <folder> --source <clone>` runs
- **THEN** the command exits 1, names `--source` and runs no phase

### Requirement: The default phase runs the stage Job in one process
`devops roadmap stage --job-item <n> --confirm` with no `--phase` SHALL run `run_stage_job` in one process and SHALL write no state file and no outcome file.

#### Scenario: No phase
- **WHEN** a test runs `devops roadmap stage --job-item 1 --confirm` with no `--phase` and a stub model
- **THEN** the command calls `run_stage_job`, builds no stage agent, and the data folder holds no `state.json` and no `outcome.json`

### Requirement: Prepare decides what needs no model
`prepare` SHALL read the round of the item and make the writes of `StageWriter.begin`. It SHALL decide the job-time premise, the false premise of the body probe and the blocker of an open plan. When one of these ends the run, `prepare` SHALL write the end in `state/` and check in. A failed GitHub read SHALL fail the item with the class `ci_infra`.

#### Scenario: A failed read of the comments
- **WHEN** `prepare` reads the comments of the item and the store raises a GitHub error
- **THEN** the item records the class `ci_infra` and the step `plan`, and the command exits 75

#### Scenario: A blocker of an open plan
- **WHEN** the body of the item cites a path that the base lacks and the plan of an open item creates
- **THEN** `prepare` returns the item to New, the agent phase writes no output, and `publish` ends with the end of `prepare`

### Requirement: Prepare writes the run of the agent
When no decision ends the run, `prepare` SHALL clone the repository at the tip of the default branch. It SHALL commit the scaffold of the change folder with its date. It SHALL write the state file and an issue listing of at most 1 MiB in `state/`, and the inputs in `work/`. The listing SHALL be a list of `IssueRecord` with the number, the title, the URL and the state, and the body of the item only. A fixed text SHALL stand for the title of an issue that `trust.is_trusted` does not accept.

#### Scenario: A run that goes on
- **WHEN** `prepare` runs for a Ready item with two comments of a person and no false premise
- **THEN** the head of the clone holds the dated scaffold, and the inputs hold the body and the two comments whole

#### Scenario: A large repository
- **WHEN** the open issues of the store hold more than 1 MiB of text
- **THEN** the listing holds the body of the item only, and its size is below 1 MiB

#### Scenario: An issue of an account with no write access in the listing
- **WHEN** an active change folder of the base names a closed issue whose author has the association `NONE`
- **THEN** the record of that issue holds its number, its state and the text `(title left out: an account with no write access opened the item)` in place of its title, and the record of the item holds the title of the item

### Requirement: The agent phase holds no GitHub credential
`--phase agent` SHALL refuse to start when its environment holds `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, `GH_TOKEN` or `GITHUB_TOKEN`, or when the token lookup of the session finds a gh login. It SHALL refuse an output folder that is there before its outputs.

#### Scenario: A token in the environment
- **WHEN** the agent phase starts with `GITHUB_TOKEN` in its environment
- **THEN** it raises an error that names the variable, makes no model call and writes no output

#### Scenario: An output folder that is there
- **WHEN** `out/` is there before the agent phase starts
- **THEN** the phase raises an error, makes no model call and writes no output

### Requirement: The stage agent is stock Coder with the three checks
The stage agent SHALL be one pydantic-ai `Agent` with `LocalWorkspace` at the clone, whose `env` holds a scratch `HOME` and `DEVOPS_CLI_CONFIG`. It SHALL hold `Coder` with `repo_context=False`, no `delegate_task` and its stock shell. `RequireVerification` SHALL have `exempt_paths=()` and patterns for the three checks in order. The run SHALL have no request limit.

#### Scenario: The capability list
- **WHEN** a test builds the stage agent with a clone and a stub model
- **THEN** the capabilities hold `LocalWorkspace`, `Coder` and `RequireVerification` with the three patterns in order, and each tool is a tool of the harness

#### Scenario: A recheck with no base
- **WHEN** the agent runs `devops roadmap plan-recheck --source . --branch HEAD` with no `--base`
- **THEN** `RequireVerification` records no check for the command

### Requirement: The agent phase hands over only what publish reads
The agent phase SHALL write the patch of the change folder from the base, the body candidate, and a `StageOutcome`. `StageOutcome` SHALL hold the end, the names of the failed checks as an enum, and fixed count fields, and no text of the model. The end SHALL be `unverified` after `CompletionUnverifiedEvent`, else `ended`, `timeout`, `provider`, `spend_limit` or `ci_infra`.

#### Scenario: A script that writes a plan file
- **WHEN** a stub agent writes a plan file with a script that no edit pattern matches, and ends
- **THEN** the outcome holds the end `ended`, and the patch holds the file

### Requirement: Publish trusts no end that the agent reports
`publish` SHALL decide the ends `ended` and `unverified` with its own checks. It SHALL accept `timeout` only after the end time in `state/`. It SHALL end a missing outcome, or an outcome outside its model, as `plan_defect`.

#### Scenario: An unverified end with good files
- **WHEN** the outcome holds `unverified`, and the files pass each check of `publish`
- **THEN** `publish` pushes the plan and opens the draft

#### Scenario: An early timeout
- **WHEN** the outcome holds `timeout` before the end time of the budget, and the files pass the checks
- **THEN** `publish` pushes the plan as for the end `ended`

#### Scenario: An outcome outside its model
- **WHEN** the outcome holds the end `premise_false` or a key outside its model
- **THEN** `publish` records `plan_defect`, exits 1 and returns no item to New

### Requirement: Publish counts only the ci_infra end of the agent toward the split limit
`publish` SHALL record an end `provider` or `spend_limit` of the agent with its class and its wait, and SHALL NOT count it toward `roadmap.stage.plan_defect_limit`. It SHALL count an end `ci_infra` of the agent toward that limit, and SHALL end as `plan_defect` the end that reaches it. `SPLIT_CLASSES` and `check_in` SHALL keep their behavior.

#### Scenario: A provider end
- **WHEN** the outcome holds the end `provider`
- **THEN** the item records `provider` with its wait, and its count of plan defects does not change

#### Scenario: Agent ci_infra ends up to the limit
- **WHEN** the outcome holds the end `ci_infra` on the third run on one body, with the limit 3
- **THEN** `publish` records `plan_defect`, and the item returns to New with the comment that asks for a split

### Requirement: Publish allows only the files of a plan
Before any check, `publish` SHALL allow only `.openspec.yaml`, `proposal.md`, `design.md`, `tasks.md` and `specs/**/spec.md` of the change folder. Each SHALL be UTF-8 text with the mode `100644`. Any other change, and a patch that `publish_patch` refuses, SHALL end as `plan_defect`, with no push.

#### Scenario: A path outside the change folder
- **WHEN** the patch of the agent changes `src/devops_cli/__init__.py` and the change folder
- **THEN** `publish` records `plan_defect`, exits 1 and pushes no branch

#### Scenario: A link
- **WHEN** the patch of the agent adds a link in the change folder
- **THEN** `publish` records `plan_defect`, not `ci_infra`, and pushes no branch

### Requirement: Publish checks the plan files in its one push
`publish` SHALL push once: the writer SHALL call `publish_patch`, with the checks in `before_push`. The checks SHALL refuse a secret and a `created` date that is not the date of `prepare`. They SHALL run `check_openspec`, `openspec validate --strict` and `recheck_plans` on the new tree, with the base, the default branch and the listing of `state/`.

#### Scenario: An ended outcome with a refused folder
- **WHEN** the outcome holds the end `ended` and the recheck refuses the change folder of the new tree
- **THEN** `publish` records `plan_defect`, exits 1 and pushes no branch

### Requirement: Publish classes the findings of its checks
`publish` SHALL end as `ci_infra` only a fixed list. The list holds the gate checks `version`, `configuration`, `skills` and `instructions`, a missing tool, and a network or GitHub error. A plan whose only finding is `group-over-budget` SHALL stop with `_stop_on_budget`, with no failure. Each other finding SHALL end as `plan_defect`.

#### Scenario: An OpenSpec off its pin
- **WHEN** the `openspec` on PATH has another version than `package-lock.json` pins, and the plan files pass each other rule
- **THEN** `publish` records `ci_infra`, pushes no branch and exits 75

#### Scenario: An overlap of two changes
- **WHEN** the plan modifies a requirement that another active change modifies
- **THEN** `publish` records `plan_defect`, exits 1 and pushes no branch

#### Scenario: A group over the budget
- **WHEN** the only finding of the checks is `group-over-budget`
- **THEN** `publish` posts the owner question of `_stop_on_budget`, records no failure and pushes no branch

### Requirement: Publish builds the texts of the plan with the stage functions
`publish` SHALL build the title and the body with the stage builder that `plan-recheck --candidate` uses. The title SHALL come from the summary of the candidate, else from the issue title. The body SHALL come from the candidate, else from the Why of the proposal, else from the issue title. A closing keyword SHALL end the item as `plan_defect`.

#### Scenario: A body text that the form refuses
- **WHEN** the text of the candidate is longer than the room of the plan body
- **THEN** the body holds the Why section of the proposal, and the item gets no failure

### Requirement: Publish cleans each text before the writer of phase all
Each text of `publish` SHALL go through `safe_text` once. Before it calls the writer, `publish` SHALL remove each control character other than the line feed from each text that it hands over. It SHALL fit the plan-state comment to 65536 characters. The writer SHALL keep its behavior for `--phase all`.

#### Scenario: A handle and a control character
- **WHEN** the text of the candidate holds `@octocat`, `<b>` and the character U+001B
- **THEN** the body holds `@octocat` in one code span, `&lt;b>` once, and no U+001B

#### Scenario: Long group titles
- **WHEN** the group titles of the plan give a plan-state comment of more than 65536 characters
- **THEN** the posted comment holds at most 65536 characters, the plan files keep the full titles, and the item gets no failure

### Requirement: Publish writes from a clone of its own
`publish` SHALL clone the repository at the base of `prepare` into a folder of its own home, and SHALL give that clone to the writer. It SHALL run no git command in a folder under `work/`.

#### Scenario: The git commands of publish
- **WHEN** a test records the folder of each git command of a `publish` that stages a plan
- **THEN** no folder of a command is under `work/`

### Requirement: The same plan gives the same publish in both forms
For one plan and one commit time, the separate phases SHALL push the same commit as `--phase all`. They SHALL write the same title, body, labels, record and comments.

#### Scenario: One plan in both forms
- **WHEN** a stub agent writes the files and the candidate that `--phase all` renders for one stub plan, with a fixed commit time
- **THEN** both forms push the same commit, open a draft with the same title, body and labels, and write the same record and comments

### Requirement: The separate phases share one time budget and one request budget
`prepare` SHALL write the GitHub requests that it sent and the end time of the time budget. That end time SHALL be at most the deadline of the Job less `CONST_ROADMAP_STAGE_JOB_MARGIN_SECONDS`. The agent phase SHALL stop before a model request after that end time. `publish` SHALL count the requests of `prepare` in its budget. A SIGTERM in the agent phase SHALL write no check-in.

#### Scenario: An agent phase past its time budget
- **WHEN** the agent phase starts after the end time of the budget
- **THEN** it makes no model call and writes the end `timeout`, and `publish` checks in with the result `deadline` and exits 143

#### Scenario: A SIGTERM in the agent phase
- **WHEN** the agent phase gets a SIGTERM during the run
- **THEN** it exits with the status of its class and writes no check-in on the item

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

### Requirement: Prepare writes open pull requests with paths
The `prepare` phase SHALL write each open pull request with the paths that it changes to `work/github/pulls.json`. An entry SHALL hold the title only for a pull request whose author `trust.is_trusted` accepts. For each other pull request a fixed text SHALL stand for the title, and the entry SHALL keep the number, the state, the plan mark and the paths.

#### Scenario: Two open pull requests
- **WHEN** a test runs `prepare` with a fake client that returns two open pull requests of a person with write access, one of which changes `src/app.py`
- **THEN** `work/github/pulls.json` holds both numbers and titles, and the paths of the second include `src/app.py`

#### Scenario: An open pull request of an account with no write access
- **WHEN** a fake client returns an open plan pull request whose author has the association `NONE` and an open plan pull request of the Service App's bot, and each changes `src/app.py`
- **THEN** the entry of the first holds its number, its state, the plan mark, `src/app.py` and the text `(title left out: an account with no write access opened the item)` in place of its title, and the entry of the second holds its title

### Requirement: Prepare writes files of a named pull request
The `prepare` phase SHALL write the files of each pull request that the item body names to `work/github/pull-files/<number>.json`. The file SHALL hold the patch text only for a pull request whose author `trust.is_trusted` accepts. For each other pull request, and for one whose author `prepare` could not read, the file SHALL hold the name and the status of each changed file, a null `patch` and a `note` with one fixed line.

#### Scenario: Named pull request
- **WHEN** a test runs `prepare` for an item whose body names #56, a pull request of a person with write access, with a fake client that returns one changed file with a patch
- **THEN** `work/github/pull-files/56.json` holds the path and the patch of that file

#### Scenario: A pull request of an account with no write access
- **WHEN** the body names pull request #56 of an account that has no write access, and the fake client returns one changed file with a patch
- **THEN** `work/github/pull-files/56.json` holds the name, the status and the counts of that file, a null `patch` and the `note` "An account with no write access opened this pull request. Its patch text is left out."

#### Scenario: A pull request whose author could not be read
- **WHEN** the body names pull request #56, the read of item #56 fails, and the read of its files gives one changed file with a patch
- **THEN** `work/github/pull-files/56.json` holds a null `patch` and the `note`

#### Scenario: The patch of a pull request of a bot
- **WHEN** the body names #56, a pull request whose author has the association `CONTRIBUTOR` and the login of the Service App's bot, `github-actions[bot]` or `dependabot[bot]`
- **THEN** `work/github/pull-files/56.json` holds the patch for the first two logins and a null `patch` for the third

### Requirement: Issue index is newline-delimited and bounded
The `prepare` phase SHALL write the open issues whose author `trust.is_trusted` accepts to `work/github/issue-index.jsonl` as one JSON object per line, with at most 1000 records and a body of at most 500 characters. An open issue of another account SHALL get no line.

#### Scenario: Repository with 3000 open issues
- **WHEN** a test runs `prepare` with a fake client that returns 3000 open issues of a person with write access, each with a body of 2000 characters
- **THEN** `work/github/issue-index.jsonl` holds at most 1000 lines, each body is at most 500 characters, and the file is at most 1 MiB

#### Scenario: An open issue of an account with no write access
- **WHEN** a fake client returns one open issue of a person with write access and one open issue whose author has the association `NONE`
- **THEN** `work/github/issue-index.jsonl` holds one line, with the number, the title, the labels and the body of the first issue

### Requirement: A shell search finds an issue in the index
The open-issue index MUST let a shell search find an open issue by a word of its title or body.

#### Scenario: Word that only one open issue has
- **WHEN** a test runs `prepare` with a fake client that returns an open issue #4211 with the word `nondisruptive` in its body, and then runs `grep -i nondisruptive work/github/issue-index.jsonl`
- **THEN** the output holds `#4211` and no other issue number

### Requirement: Coder prompt names the snapshot files
The stage Coder prompt `roadmap_stage_coder.md` SHALL name `work/github/issues/`, `work/github/pulls.json`, `work/github/pull-files/` and `work/github/issue-index.jsonl` and tell the Coder to read them with its shell.

#### Scenario: Prompt for the stock Coder
- **WHEN** a test builds the stage Coder prompt
- **THEN** the prompt holds each path and a shell command that searches `work/github/issue-index.jsonl`

### Requirement: Agent phase offers no custom GitHub read tool
The `--phase agent` stage run SHALL offer only the stock Coder tools and no `read_issue` or `find_issues` tool.

#### Scenario: Agent phase tool list
- **WHEN** a test runs the stage agent phase with a fake Coder
- **THEN** `script.tools_offered` equals `stock.tools_offered`

### Requirement: Phase all keeps the live reads
A run of `--phase all` MUST keep the live GitHub reads and write no file under `work/github/`.

#### Scenario: Phase all run
- **WHEN** a test runs `--phase all` for an item with a fake GitHub client
- **THEN** the client receives the issue reads and no file under `work/github/` is written

### Requirement: A failed read does not stop prepare
The `prepare` phase SHALL record a failed GitHub read in `work/github/errors.json` and continue with the other reads.

#### Scenario: One read fails
- **WHEN** a test runs `prepare` with a fake client that raises for #34 and returns data for #12
- **THEN** `work/github/issues/12.json` exists, no `work/github/issues/34.json` exists, and `work/github/errors.json` names #34
