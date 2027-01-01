# roadmap-stage/phases Specification

## Purpose
The phases `prepare`, `agent` and `publish` of the stage Job on one run folder. What each phase holds and decides, the stock `Coder` agent and its three checks, and the outputs that pass to `publish` as data. The checks of `publish` before its one push. The command has no phase that runs the stage Job in one process.

## Requirements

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

### Requirement: The agent phase hands over only what publish reads
The agent phase SHALL write the patch of the change folder from the base and a `StageOutcome`. `StageOutcome` SHALL hold the end and fixed count fields, and no text of the model. The end SHALL be `unverified` after `CompletionUnverifiedEvent`, else `ended`, `timeout`, `provider`, `spend_limit`, `ci_infra` or `setup`.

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
`publish` SHALL push once: the writer SHALL call `publish_patch`, with the checks in `before_push`. The checks SHALL refuse a secret and a `created` date that is not the date of `prepare`. They SHALL run `openspec validate --strict` on the new tree. When `check_content` refuses a file for text that `redact_text` changes, the failure detail SHALL name the file path, the 1-based line number of the first finding, and the `<masked-...>` label without exposing the secret value or line text.

#### Scenario: An ended outcome with a refused folder
- **WHEN** the outcome holds the end `ended` and `openspec validate --strict` refuses the change folder of the new tree
- **THEN** `publish` records `plan_defect`, exits 1 and pushes no branch

#### Scenario: A plan file holds text that looks like a secret
- **WHEN** `check_content` inspects a plan file containing a secret pattern recognized by `redact_text`
- **THEN** `publish` records `plan_defect` whose `stage.failed_detail` names the file path, the 1-based line number, and the `<masked-...>` label, and omits the secret value

### Requirement: Publish writes from a clone of its own
`publish` SHALL clone the repository at the base of `prepare` into a folder of its own home, and SHALL give that clone to the writer. It SHALL run no git command in a folder under `work/`.

#### Scenario: The git commands of publish
- **WHEN** a test records the folder of each git command of a `publish` that stages a plan
- **THEN** no folder of a command is under `work/`

### Requirement: The separate phases share one time budget and one request budget
`prepare` SHALL write the GitHub requests that it sent and the end time of the time budget. That end time SHALL be at most the deadline of the Job less `CONST_ROADMAP_STAGE_JOB_MARGIN_SECONDS`. The Coder agent phase SHALL pass the seconds left as `timeout=` to `Agent.run_sync` so it stops at that end time. `publish` SHALL count the requests of `prepare` in its budget. A SIGTERM in the agent phase SHALL write no check-in.

#### Scenario: An agent phase past its time budget
- **WHEN** the agent phase starts after the end time of the budget
- **THEN** it makes no model call and writes the end `timeout`, and `publish` checks in with the result `deadline` and exits 143

#### Scenario: A hanging model call past its time budget
- **WHEN** a Coder model call hangs past the end time of the budget
- **THEN** the run timeout stops the call, the agent phase records one model request and writes the end `timeout`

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

### Requirement: Agent phase offers no custom GitHub read tool
The `--phase agent` stage run SHALL offer only the stock Coder tools and no `read_issue` or `find_issues` tool.

#### Scenario: Agent phase tool list
- **WHEN** a test runs the stage agent phase with a fake Coder
- **THEN** `script.tools_offered` equals `stock.tools_offered`

### Requirement: A failed read does not stop prepare
The `prepare` phase SHALL record a failed GitHub read in `work/github/errors.json` and continue with the other reads.

#### Scenario: One read fails
- **WHEN** a test runs `prepare` with a fake client that raises for #34 and returns data for #12
- **THEN** `work/github/issues/12.json` exists, no `work/github/issues/34.json` exists, and `work/github/errors.json` names #34

### Requirement: The stage agent is stock Coder with the one check
The stage agent SHALL be one pydantic-ai `Agent` with `LocalWorkspace` at the clone. It SHALL hold `Coder` with `repo_context=False`, no `delegate_task` and its stock shell. `RequireVerification` SHALL have `exempt_paths=()` and one pattern, the command `openspec validate <change> --strict`. The run SHALL have no request limit.

#### Scenario: The capability list
- **WHEN** a test builds the stage agent with a clone and a stub model
- **THEN** the capabilities hold `LocalWorkspace`, `Coder` and `RequireVerification` with the one pattern, and each tool is a tool of the harness

### Requirement: The stage prompt is neutral
The stage prompt SHALL name no devops-cli command, path or module, and SHALL read correctly for a repository with another layout. It SHALL name `AGENTS.md`, `README.md` and `CONTRIBUTING.md`, SHALL tell the agent to run the setup commands that they name before the work starts, and SHALL state that a repository with no setup command is not an error. It SHALL tell the agent that an INFO line of `openspec validate --strict` is a fault.

#### Scenario: The prompt text
- **WHEN** a test reads the stage prompt files
- **THEN** the files hold no `uv run devops`, no `src/devops_cli` and no `devops_cli` module name, and they name the three documents and the INFO rule

### Requirement: The agent phase prepares the workspace
Before the first model request, the agent phase SHALL check that the checkout is on the issue branch and that `pre-commit --version` exits 0. When the checkout holds `.pre-commit-config.yaml`, it SHALL install the hooks with `pre-commit install --install-hooks` from the trusted copy of the configuration, in the environment of the agent shell.

#### Scenario: A clean clone
- **WHEN** a test runs the workspace setup on a clean clone of a fake remote
- **THEN** the checkout is on the issue branch at the base commit, `pre-commit --version` is recorded, and the install runs in the same `HOME`, `PATH` and `PRE_COMMIT_HOME` as the agent shell

#### Scenario: A wrong branch
- **WHEN** a test runs the workspace setup on a checkout of another branch
- **THEN** the phase ends before any model request

### Requirement: A fault of the setup ends the phase as an infrastructure fault
A missing `pre-commit`, a wrong branch and a failed hook install SHALL end the agent phase as `setup` before any model request. `publish` SHALL record a `setup` end with the class `ci_infra` and its wait, and SHALL NOT count it toward the plan defect limit. A `ci_infra` end of the agent run SHALL count as before.

#### Scenario: A missing pre-commit
- **WHEN** a test runs the workspace setup with no `pre-commit` on the path
- **THEN** the phase ends as `setup` before any model request

#### Scenario: A setup end at the limit
- **WHEN** the outcome holds the end `setup` on the third run on one body, with the limit 3
- **THEN** `publish` records `ci_infra`, the item stays out of New and the count of plan defects does not change

### Requirement: A missing Makefile or make target warns
The agent phase SHALL log the `repository_warnings` text for a repository with no Makefile or with no `install`, `lint`, `test` or `build` target, SHALL give the text to the agent in the task, and SHALL NOT fail the run for it.

#### Scenario: A repository with no Makefile
- **WHEN** a test runs the workspace setup on a checkout with no Makefile
- **THEN** the log holds the warning, the task text holds it, and the run continues with exit 0

### Requirement: The one check of the plan form is openspec validate
The stage job SHALL check the form of a plan with `openspec validate <change> --strict` and the refusals of publish, and with no other plan-shape check. An INFO finding SHALL count as a refusal. The text checks SHALL require no part of a plan beyond the lines that their requirements name. The plan pull request title SHALL be `docs(spec): plan #N <summary>` and its body SHALL hold `Plans #N` and `Change: <folder>` with no closing keyword.

#### Scenario: A neutral plan
- **WHEN** a test publishes a plan with a delta, a proposal and tasks that run `make test`, with no `design.md` and no `Reads` or `Changes` lines
- **THEN** publish accepts the plan, pushes the branch with the lease, and the recorded commands hold the branch check, `pre-commit --version` and `openspec validate --strict` and no other plan check

#### Scenario: An INFO-only finding
- **WHEN** a test publishes a plan for which the tool exits 0 and prints an INFO line
- **THEN** publish refuses the plan

### Requirement: Plan readers accept any plan that passes openspec validate
The implement job, the review step, the held check and `implement_parallel` SHALL NOT reject a plan for the shape of its `verify` commands, for a missing `design.md` or for a missing `Reads` or `Changes` line. A plan with no `Changes` line SHALL have an empty change set and SHALL run alone.

#### Scenario: A plan with repository-native commands
- **WHEN** a test gives the implement judge a change whose tasks run `make test`, with no `design.md`
- **THEN** the judge accepts the change and names no plan-shape error

### Requirement: Publish classes the findings by tool and network faults
`publish` SHALL end as `ci_infra` only a fixed list. The list holds a missing tool, and a network or GitHub error. Each other finding SHALL end as `plan_defect`.

#### Scenario: A missing tool
- **WHEN** the `openspec` binary is not on `PATH` and the plan files pass each other rule
- **THEN** `publish` records `ci_infra`, pushes no branch and exits 75

#### Scenario: A plan that openspec refuses
- **WHEN** `openspec validate --strict` finds a problem in the plan files
- **THEN** `publish` records `plan_defect`, exits 1 and pushes no branch

### Requirement: Publish builds the fixed texts of the plan
`publish` SHALL build the title and the body of the plan pull request from the issue title with `stage_candidate.py`. The title SHALL be `docs(spec): plan #<issue> <summary>` and the body SHALL start with `Plans #<issue>`. The body SHALL hold no closing keyword.

#### Scenario: A plan pull request
- **WHEN** `publish` plans issue 12 whose title is `fix: stop the drop`
- **THEN** the title of the pull request is `docs(spec): plan #12 stop the drop`, and its body starts with `Plans #12` and holds no closing keyword

### Requirement: OpenSpec config gives a command check to an agent
`openspec/config.yaml` SHALL give a plain bullet that starts with `Pending an agent:` to a check that a named command can run after the merge, SHALL name the command and the result that the review agent posts, SHALL name the literal marker `<!-- devops-roadmap-agent-result -->` as the marker of that comment, and SHALL keep `Pending a person:` for a check that only a person can run.

#### Scenario: OpenSpec config passes the plan check
- **WHEN** `uv run openspec validate --strict` runs after the change to `openspec/config.yaml` that adds the `Pending an agent:` bullet
- **THEN** the command exits 0 and prints no error about `openspec/config.yaml`

### Requirement: Stage coder prompt names both pending bullets
The stage coder prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` SHALL name `Pending an agent:` and `Pending a person:`, SHALL give the agent bullet to a command-checked step with one review comment, SHALL name the literal marker `<!-- devops-roadmap-agent-result -->` as the marker of that comment, and SHALL give the person bullet only to a step that `SECURITY.md` Agent Steps leaves to a person.

#### Scenario: Prompt test holds the pending rule
- **WHEN** `uv run pytest -n 0 tests/roadmap/stage/test_roadmap_stage_agent_workspace.py` runs after the change to `src/devops_cli/ai/tasks/roadmap_stage_coder.md`
- **THEN** the test passes and asserts that the prompt holds both bullet prefixes

### Requirement: The stage agent records spend for each model request
`build_stage_agent` SHALL attach `spend_capability("agent_run", "stage")` so each completed model request records one entry in the spend ledger with stage `stage`, including completed requests in runs that raise later.

#### Scenario: A stage agent writes one spend record per model request
- **WHEN** `build_stage_agent` runs against a test model for one or more model requests
- **THEN** the spend ledger holds one `agent_run` record with stage `stage` for each completed request

#### Scenario: A stage run that fails after the first request keeps the first spend record
- **WHEN** a stage agent phase completes a model request and raises on a follow-up request
- **THEN** the spend ledger retains the spend record for the completed request

### Requirement: Publish refuses a plan that builds on closed work
`publish` SHALL read, once for each number, each issue and pull request that a dependency claim or a tracker claim of the plan names. It SHALL refuse as `plan_defect`, naming the number, a claimed pull request closed with no merge or issue closed as not done, and a completed issue that the plan says tracks work, when no clause of the plan says that it is closed. A failed read SHALL be `ci_infra`. The stage prompt SHALL tell the writer to cite the open item.

#### Scenario: A plan builds on an issue closed as not planned
- **WHEN** the design of a plan assumes the build of an issue that GitHub closed as not planned
- **THEN** `publish` records `plan_defect` whose detail names the number, and pushes no branch

#### Scenario: A plan calls a completed issue the tracker
- **WHEN** a plan says that `#10043 tracks the cause`, and #10043 is closed
- **THEN** `publish` records `plan_defect` whose detail names `#10043`

#### Scenario: A plan that names the state
- **WHEN** a plan depends on #10053 and says `Closed as not planned: #9001, #10053.`
- **THEN** `publish` reads each number once and pushes the branch of the plan

#### Scenario: A failed read
- **WHEN** GitHub refuses the read of a claimed number
- **THEN** `publish` records `ci_infra`, pushes no branch and exits 75

### Requirement: A plan that finds its premise false returns the item
`publish` SHALL return the item to New, open no plan pull request and record `refine.next_step` as `edit` when a line of the `## Feasibility` section of the proposal is the verdict `Premise verdict: false`, with any text after it. It SHALL read the premise from no other text, and a code block or a quote is no verdict. The comment SHALL hold that line with each secret masked. The stage prompt SHALL ask for one line `Premise verdict: holds` or `Premise verdict: false`.

#### Scenario: A plan that says the alert of the issue no longer exists
- **WHEN** the Feasibility section holds `**Premise verdict:** false. The alert of the issue no longer exists.`
- **THEN** the item is New, the comment holds that line, and `publish` pushes no branch and opens no pull request

#### Scenario: A plan that confirms its premise
- **WHEN** `publish` reads a proposal with the verdict `Premise verdict: holds`
- **THEN** `publish` pushes the branch of the plan

#### Scenario: Prose speaks of a false premise
- **WHEN** the verdict is `holds` and the section says `The alert is replaced by a recording rule in this change.`
- **THEN** `publish` pushes the branch of the plan

#### Scenario: A change with only a proposal
- **WHEN** the verdict is `false` and the change holds only `proposal.md` and `.openspec.yaml` with `skip_specs: true`
- **THEN** `publish` returns the item to New

### Requirement: The task of an alert issue names the merged changes of the alert
For an incident issue of an alert, `prepare` SHALL read the filing time of the issue and each commit of the staged commit since that time whose message names the alert as a whole word, and the task of the agent SHALL hold them. The task SHALL say whether Alertmanager reported the alert as firing when the run started. A failed read SHALL fail the item with the class `ci_infra`.

#### Scenario: A merged fix names the alert
- **WHEN** `prepare` runs for an issue of alert `GitHubSettingsDriftFailed`, and one commit since the filing time names that alert
- **THEN** the task holds the subject of that commit and no subject of a commit that does not name the alert

#### Scenario: The task states the firing state
- **WHEN** `prepare` runs for an alert issue
- **THEN** the task says that Alertmanager reported the alert as firing, or as not firing

#### Scenario: The read of the filing time fails
- **WHEN** GitHub refuses the read of the issue
- **THEN** the item records the class `ci_infra` and the agent phase writes no output

#### Scenario: Another issue
- **WHEN** `prepare` runs for an issue with no incident marker
- **THEN** the task names no alert and `prepare` does not read the issue again

### Requirement: A plan of an alert issue names its cause
`publish` SHALL refuse as `plan_defect` the plan of an incident issue of an alert when the proposal, the design and the tasks hold no line `Cause:` that names a cause. A line that says `unknown`, `none`, `n/a`, `tbd` or `not yet known`, bold or not, SHALL name none.

#### Scenario: A plan that only ends a failed run `Succeeded`
- **WHEN** the plan of an alert issue has no line `Cause:`, or the line `**Cause:** unknown`
- **THEN** `publish` records `plan_defect` with a detail that names the line, and pushes no branch

#### Scenario: A plan that names its cause
- **WHEN** the plan of an alert issue has the line `Cause:` with a cause
- **THEN** `publish` pushes the branch of the plan

### Requirement: A plan that parses outside output names its sample
`publish` SHALL refuse as `plan_defect` a plan with no `Sample source:` line when one line says that the code parses or decodes output and holds a command, of a tool other than `devops` and `openspec`, that asks for JSON. A section of rejected alternatives and the section `Existing Tool Considered` SHALL not count.

#### Scenario: A plan parses the output of an outside command with no sample
- **WHEN** a design says that the adapter runs `kilo run --format json` and decodes each line, with no `Sample source:` line
- **THEN** `publish` records `plan_defect` whose detail names `Sample source`, and pushes no branch

#### Scenario: The prompt asks for the line
- **WHEN** the stage agent reads its prompt
- **THEN** the prompt asks a plan that parses the output of a tool that the repository does not own for a line `Sample source:` with the capture command or the schema link

#### Scenario: A test of the repository is the source
- **WHEN** the line `Sample source:` names only a test file of the repository
- **THEN** `publish` records `plan_defect`

#### Scenario: A capture command or a schema link
- **WHEN** the line `Sample source:` holds a command of the parsed tool in a code span, or the link of a schema
- **THEN** `publish` pushes the branch of the plan

#### Scenario: A verification line parses nothing
- **WHEN** the only such command is in a `Verification:` line
- **THEN** `publish` pushes the branch of the plan

#### Scenario: A test fixture is no parser
- **WHEN** a design says that the test fixtures of `kubectl get pods -o json` move to another folder
- **THEN** `publish` pushes the branch of the plan

### Requirement: The Kilo stage engine records gateway spend

The Kilo stage engine SHALL record one spend ledger entry for each `step_finish` event of a Kilo run, with `provider="gateway"`, stage `stage`, request type `agent_run`, call path `kilo_cli`, the gateway route of the stage task as its model and the gateway host as its server. Each entry SHALL add to `devops_cli_ai_spend_usd_total` with `provider="gateway"` and the `row` of the request scope. The token counts of an entry SHALL come from `part.tokens` of the event, as its scenario gives them.

#### Scenario: A Kilo stage run records one spend entry per step_finish event

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k records_gateway_spend` runs a Kilo stage attempt whose child prints the captured output of `kilo` 7.8.40 in `tests/fixtures/kilo/run-json-7.8.40.jsonl`, with 2 `step_finish` events of 200 input, 800 cache read, 40 output and 5 reasoning tokens each
- **THEN** the prompt count of each event is `input` + `cache.read` + `cache.write` and its completion count is `output` + `reasoning`, because Kilo counts these apart, and the spend ledger holds 2 records with `provider="gateway"`, `stage="stage"`, `request_type="agent_run"`, `call_path="kilo_cli"`, 1000 prompt tokens, 800 cache read tokens, 45 completion tokens and 5 reasoning tokens, also when the child exits nonzero

#### Scenario: The Kilo stage spend reaches the spend counter

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k emits_spend_counter` runs a Kilo stage attempt inside the request scope of the stage row
- **THEN** a `devops_cli_ai_spend_usd_total` point carries `provider="gateway"` and `row="stage"`

### Requirement: A Kilo stage run has no subagents

The Kilo stage engine SHALL deny the `task` tool of Kilo, because a subagent sends model calls that print no `step_finish` event.

#### Scenario: The config of the run denies the task tool

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k writes_patch_summary` runs a Kilo stage attempt
- **THEN** `KILO_CONFIG_CONTENT` of the child holds `"permission": {"task": "deny"}`

### Requirement: A stopped Kilo run records the spend of its finished steps

A Kilo run that the stage deadline or a SIGTERM stops SHALL record one spend ledger entry for each `step_finish` event of the output that the child wrote before the stop, with the fields of the Kilo spend requirement. A run that the deadline stops SHALL end as `timeout` with the counts of those events. A run that a SIGTERM stops SHALL raise the kill again.

#### Scenario: A stopped Kilo run keeps the spend of the steps it finished

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k stopped_run` runs a Kilo stage attempt whose child prints one `step_finish` event and then reaches the stage deadline
- **THEN** the spend ledger holds the record of that event and the attempt ends as `timeout` with the request, tool call and token counts of that event

#### Scenario: A SIGTERM stop keeps the spend of the steps it finished

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k sigterm_stop` runs the engine with a real child that prints one `step_finish` event and then sends SIGTERM to its parent
- **THEN** the engine raises `AttemptKilled` and the spend ledger holds the record of that event

### Requirement: A claim of a cited item is an explicit statement
A claim SHALL be a number after `depends on`, `builds on`, `blocked by`, `waits for`, `assumes the build of` or `tracker`, in `after #N merges` or in a `## Dependencies` section not starting `None`. The plan says that an item tracks work with `tracked in`, `open tracker`, `cause tracker is`, `#N tracks` or `#N is the open tracker`. A code block, a quote, a quoted or code span, a negated claim and another repository's number SHALL be no claim.

#### Scenario: A citation of history
- **WHEN** a plan says `#10053 named this first`, and #10053 is closed as not planned
- **THEN** `publish` does not read #10053 and pushes the branch of the plan

#### Scenario: A number of another repository
- **WHEN** a plan says `depends on dan-petty/homelab#294 and #10053`
- **THEN** `publish` reads neither number

#### Scenario: A Dependencies section
- **WHEN** the `## Dependencies` section of a design names an issue closed as not planned
- **THEN** `publish` records `plan_defect`

### Requirement: The next run of a refused plan holds the findings
When the last plan of an item was refused as `plan_defect` and the body of the item did not change since, the task of the agent SHALL hold the findings of that refusal as data.

#### Scenario: A plan refused for closed work
- **WHEN** `publish` refuses a plan that depends on #10053, and `prepare` runs again for the item
- **THEN** the task holds the finding that names #10053

### Requirement: A sample source is a schema link or a capture command
`publish` SHALL refuse as `plan_defect` a `Sample source:` line with no schema link and no capture command of the parsed tool in a code span. A test of the repository, a link into the repository and a link of an issue or a pull request SHALL be no source. The stage prompt SHALL ask a plan that parses the output of a tool that the repository does not own for that line.

#### Scenario: Text in a code span
- **WHEN** the line says `Sample source:` and then only the words `the shape of the event` in a code span
- **THEN** `publish` records `plan_defect`

#### Scenario: A link into the repository
- **WHEN** the line holds only a link to a file of the repository
- **THEN** `publish` records `plan_defect`

### Requirement: A proposal states its premise verdict
`publish` SHALL refuse as `plan_defect`, and SHALL NOT return, the plan of a proposal whose `## Feasibility` section holds no line `Premise verdict:`, or a line whose value is neither `holds` nor `false`.

#### Scenario: A proposal with no verdict line
- **WHEN** the Feasibility section holds prose and no verdict line
- **THEN** `publish` records `plan_defect` that names the line, pushes no branch and leaves the item Ready

### Requirement: Stage input holds the firing state of an alert issue
For an incident issue of an alert, `prepare` SHALL read Alertmanager at `roadmap.incident.alertmanager_url` and the stage input SHALL hold the firing state of the alert as true or false. The alert fires when Alertmanager lists an alert with label `alertname` equal to the alert of the issue, a silenced or inhibited alert included.

#### Scenario: Alertmanager reports the alert as firing
- **WHEN** the stage prepares an alert issue and Alertmanager reports the alert as firing
- **THEN** the stage input holds the firing state as true

#### Scenario: Alertmanager reports the alert as not firing
- **WHEN** the stage prepares an alert issue and Alertmanager reports the alert as not firing
- **THEN** the stage input holds the firing state as false

#### Scenario: A silenced or inhibited alert fires
- **WHEN** the stage prepares an alert issue and the alert is silenced or inhibited in Alertmanager
- **THEN** the stage input holds the firing state as true and the issue stays open

#### Scenario: A quiet alert with no merged fix still starts the agent
- **WHEN** the stage prepares an alert issue, Alertmanager reports the alert as not firing, and no merged `fix` commit since the issue was filed names the alert
- **THEN** the stage input holds the firing state as false and the job starts the agent phase

### Requirement: The stage stops when Alertmanager is unreachable
The stage MUST end the run as `ci_infra`, write no agent input and start no agent when it cannot read the firing state of an alert issue from Alertmanager, including when `roadmap.incident.alertmanager_url` is unset.

#### Scenario: Alertmanager request fails
- **WHEN** the stage prepares an alert issue and the request fails, the reply is not JSON, or the list holds no alert of the issue and no `Watchdog`
- **THEN** the stage writes no agent input, starts no agent and ends as `ci_infra`

#### Scenario: Alertmanager URL is unset
- **WHEN** the stage prepares an alert issue and `roadmap.incident.alertmanager_url` is unset
- **THEN** the stage writes no agent input, starts no agent and ends as `ci_infra`

### Requirement: A quiet alert with a merged fix closes the issue
The stage SHALL close an alert issue as completed with a comment when the alert is not firing and a merged commit of the Conventional Commit type `fix` since the issue was filed names the alert as a whole word. It SHALL write no agent input, start no agent and open no plan pull request.

#### Scenario: Quiet alert with a merged fix
- **WHEN** the stage prepares an alert issue, the alert is not firing, and the merged-commit lookup finds a `fix` commit since the issue was filed that names it
- **THEN** the stage closes the issue and writes no plan

#### Scenario: An issue that a person reopened or that quotes an incident
- **WHEN** the alert is not firing and a `fix` commit names it, and a person reopened the issue, or its body does not start as the incident job writes it
- **THEN** the issue stays open and the job starts the agent phase

#### Scenario: A plan or a document that names the alert
- **WHEN** the alert is not firing, and only a `docs` commit, or a commit that names a longer alert name, holds the text
- **THEN** the issue stays open and the job starts the agent phase

### Requirement: Cause check uses the #10274 and #10056 fixtures
The Cause check test SHALL use the plan of #10283 from pull request #10293 and alert issue bodies in the same form for #10274 and #10056, with the #10283 body already in the test.

#### Scenario: Cause check with #10274 and #10056 fixtures
- **WHEN** the Cause check test runs with the plan of #10293 and alert issue bodies in the same form for #10274 and #10056
- **THEN** the check refuses each plan that has no `Cause:` line

### Requirement: The Kilo stage engine keeps the full model name

The Kilo stage engine SHALL remove from the resolved stage model name only a prefix that names a provider. A model tag SHALL stay part of the name.

#### Scenario: A tagged model with no provider prefix

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k keeps_a_model_tag` resolves the stage endpoint with provider `ollama` and model `qwen3.8:27b`
- **THEN** the model is `qwen3.8:27b` and the base URL is none

#### Scenario: A gateway model keeps its tag

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k removes_the_provider_prefix` resolves the stage endpoint with provider `gateway` and model `qwen3.8:27b`
- **THEN** the model is `qwen3.8:27b` with no `openai-chat:` prefix, and the base URL is the gateway URL

### Requirement: The Kilo stage engine starts no run without a gateway URL

The Kilo stage engine SHALL end a run as `setup`, and start no `kilo` child, when the stage endpoint has no base URL.

#### Scenario: No base URL resolves

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k no_gateway_url` runs the engine with a provider that gives no base URL
- **THEN** the run ends as `setup`, no child starts, and the stop line names `ConfigurationError`

### Requirement: The stage prompt lists what the implement agent can reach
The stage prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` SHALL state that the implement agent can reach only the checkout, the model gateway, GitHub and the package hosts of Python, npm, OpenTofu and Ansible, and that a proxy refuses each other public host. It SHALL forbid a plan task that needs a refused host, the cluster, a metric store or a provider account.

#### Scenario: A planner drafts a cluster task
- **WHEN** the stage agent plans an item, and one step of the work needs a refused host, the cluster, a metric store or a provider account
- **THEN** the agent writes no plan task for that step

### Requirement: The stage prompt marks a post-merge read as pending an agent
The stage prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` SHALL direct the planner to write a read that can run after the merge as a plain bullet that starts with `Pending an agent:`, names the read and gives its command in a code span. It SHALL also direct the planner to name the literal marker `<!-- devops-roadmap-agent-result -->` in the comment that holds the result of that read.

#### Scenario: A read can run after the merge
- **WHEN** the stage agent plans an item that needs a read, and the read can run after the merge
- **THEN** the agent writes a plain bullet that starts with `Pending an agent:`, names the read and gives its command in a code span

### Requirement: The stage prompt returns an item whose wanted result is a live read
The stage prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` SHALL direct the plan job to return the item and name the read when the wanted result of the item is, or first needs, a live read that needs the cluster, a metric store or a provider account.

#### Scenario: The wanted result is a live read
- **WHEN** the wanted result of an item is, or first needs, a live read that needs the cluster, a metric store or a provider account
- **THEN** the agent writes the verdict `false` and names the read, and the plan job returns the item and opens no pull request

### Requirement: The agent phase checks the plan and repairs it one time
After the stage agent ends, the agent phase SHALL run the premise run, the search and the confirm run of `review_confirm` on a commit of the base with the change folder. When the confirm run confirms a blocking defect, the same agent SHALL get the defects one time, with the messages of its run. No second check SHALL follow. A Kilo run, a plan with a false premise, and a run with less than `CONST_ROADMAP_STAGE_PLAN_CHECK_MIN_SECONDS` of its budget left SHALL have no check.

#### Scenario: A plan that misses a caller
- **WHEN** the check confirms that a caller gives a wrong result with the plan as written
- **THEN** the agent gets that defect in one more run, and the patch holds the repaired plan

#### Scenario: A sound plan
- **WHEN** the check confirms no blocking defect and `text_findings` gives no finding
- **THEN** the agent gets no second run, and the patch holds the plan as the agent wrote it

#### Scenario: An edit outside the change folder
- **WHEN** the clone holds an edit of the agent outside the change folder and the check reads that file
- **THEN** the check gets the text of the base

#### Scenario: Too little time
- **WHEN** the plan is written and less than the least time of the check is left
- **THEN** the phase makes no check, and the patch holds the plan

### Requirement: The premise run asks whether the failure of the issue can occur
The premise run SHALL follow the input of the issue from the start of a real run to the failure. It SHALL have the prompt `roadmap_review_premise.md`, and the read tools and the budget of the search. Only its answer `no` SHALL give the confirm run one claim, which holds the file and line that decides and the reason. A confirmed claim SHALL go into the one repair, and the task of the repair SHALL ask for the premise verdict `false` when the agent agrees.

#### Scenario: No real run reaches the failure
- **WHEN** the premise run answers `no`, the confirm run confirms the claim, and the agent writes `Premise verdict: false` with the reason in the repair
- **THEN** `publish` returns the item to New, the comment holds the reason, and no plan pull request opens

#### Scenario: Another answer
- **WHEN** the premise run answers `yes`, `not_a_failure` or `unknown`, and the search gives no blocking claim
- **THEN** the phase makes no confirm run and the agent gets no second run

#### Scenario: The confirm run finds a real run
- **WHEN** the premise run answers `no` and the confirm run answers false for the claim
- **THEN** the agent gets no second run, and the patch holds the plan

### Requirement: A failed plan check holds no plan back
A check that raises SHALL leave the end of the phase as it is, and the patch SHALL hold the plan. When a repair of defects alone stops, or ends with no check of its edits, the patch SHALL hold the plan that the check read. The phase SHALL write one log line with the result, the count of the defects, the model calls and the cost of the check, and with no text of the model. The outcome SHALL count the stage agent alone.

#### Scenario: The model refuses the check
- **WHEN** a model call of the check fails
- **THEN** the outcome holds the end `ended`, the patch holds the plan, and the log line names the type of the error

#### Scenario: The repair stops
- **WHEN** the repair of a defect changes the plan and then a model call fails
- **THEN** the patch holds the plan that the check read

#### Scenario: The repair changes nothing
- **WHEN** the agent ends the repair with no edit
- **THEN** the patch holds the plan, the end of the phase is the one of the first run, and the log line says `kept`

### Requirement: Stage input holds the Prometheus rule and the series of an alert
For an incident issue of an alert, `prepare` SHALL read each alerting rule named like the alert from Prometheus (`/api/v1/rules`) at `prometheus.url`, and the instant result of each of their expressions (`/api/v1/query`). The stage input SHALL hold each expression with a text of the series of that expression, each with its label set and its instant value. `prepare` SHALL send no Prometheus request for an issue that reports no alert.

#### Scenario: A firing alert series
- **WHEN** a recorded Prometheus rules reply holds an alerting rule named `GitHubSettingsDriftFailed` with the expression `up == 0`, and a recorded instant reply holds one series with the labels `alertname="GitHubSettingsDriftFailed", instance="api-1"` and the value `0`
- **THEN** the stage input holds the expression `up == 0`, and the task of the agent holds the label set `alertname="GitHubSettingsDriftFailed", instance="api-1"` with the value `0`

#### Scenario: An instant reply and a range reply with no series
- **WHEN** a recorded instant reply holds no series and the range reply holds no series
- **THEN** the stage input holds the expression, and the task of the agent states that the expression returned no series

#### Scenario: A rules reply with no rule of the alert
- **WHEN** a recorded rules reply holds alerting rules and none of them is named like the alert
- **THEN** the stage input holds no expression, `prepare` sends no instant query, and the task of the agent states that Prometheus held no alerting rule named like the alert

#### Scenario: A rule of another name
- **WHEN** a recorded rules reply holds an alerting rule named `GitHubSettingsDriftFailedV2` and no rule named `GitHubSettingsDriftFailed`
- **THEN** the stage input holds no expression

#### Scenario: A recording rule of the same name
- **WHEN** a recorded rules reply holds a rule named like the alert with the type `recording` and no alerting rule of that name
- **THEN** the stage input holds no expression

#### Scenario: Two alerting rules with one name
- **WHEN** a recorded rules reply holds two alerting rules named `GitHubSettingsDriftFailed` with the expressions `up == 0` and `up == 1`, and a recorded instant reply holds a series for each expression
- **THEN** the stage input holds both expressions, each with the series of its own expression

#### Scenario: Another issue
- **WHEN** `prepare` runs for an issue that reports no alert
- **THEN** `prepare` sends no request to Prometheus

### Requirement: The stage Workflow gives the Prometheus URL to prepare
The `prepare` container of WorkflowTemplate `roadmap-stage` in `k8s/devops/workflowtemplate-stage.yaml` SHALL carry the env `DEVOPS_CLI_PROMETHEUS_URL` of `prometheus.url`, and the `agent` and `main` containers SHALL carry none.

#### Scenario: The stage Workflow with the env validates
- **WHEN** `uv run devops k8s lint k8s/devops` runs on the change
- **THEN** the command exits 0 with the env `DEVOPS_CLI_PROMETHEUS_URL` on the `prepare` container of `k8s/devops/workflowtemplate-stage.yaml` and on neither the `agent` nor the `main` container

#### Scenario: The workflow manifests pass kubeconform
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs on the change
- **THEN** the command exits 0

### Requirement: Stage input holds the 7-day maximum and minimum of each series
When the expression selects at least one series, `prepare` SHALL read the range of the expression over `CONST_ROADMAP_STAGE_ALERT_RANGE_DAYS` days at the step `CONST_ROADMAP_STAGE_ALERT_RANGE_STEP` of 5 minutes (`/api/v1/query_range`). The text of each series SHALL hold the maximum and the minimum of its samples over that range. When the expression selects no series, `prepare` SHALL send no range query and the text SHALL hold no maximum or minimum.

#### Scenario: A range reply over 7 days
- **WHEN** a recorded range reply holds the samples of a series over 7 days whose smallest value is `0` and whose largest value is `3`
- **THEN** the task of the agent holds the label set of that series with the maximum `3` and the minimum `0`

#### Scenario: The range read uses the step of 5 minutes
- **WHEN** `prepare` sends the range query of an expression that selects a series
- **THEN** the request holds the step `5m`, and its start and end are 7 days apart

#### Scenario: An expression that selects no series
- **WHEN** the expression of the alerting rule is `1`
- **THEN** `prepare` sends no range query, and the text of the series holds the instant value and no maximum or minimum

#### Scenario: A series that the range reply does not hold
- **WHEN** the instant reply holds 2 series and the range reply holds one of them
- **THEN** the text holds a maximum and a minimum for the series that the range reply holds, and the value alone for the other series

### Requirement: The text holds each series of the range reply
The text SHALL hold each series of the range reply, also when the instant reply does not hold it. The series of the instant reply SHALL come first, and each other series of the range reply SHALL hold `value=none now` with its maximum and minimum. `prepare` SHALL send the range query also when the instant reply holds no series.

#### Scenario: A series that only the range reply holds
- **WHEN** the instant reply holds no series and the range reply holds a series with the smallest value `0` and the largest value `3`
- **THEN** the task of the agent holds the label set of that series with `value=none now`, the maximum `3` and the minimum `0`, and does not state that the expression returned no series

#### Scenario: Both replies hold no series
- **WHEN** the instant reply and the range reply hold no series
- **THEN** the task of the agent states that the expression returned no series

### Requirement: A failed Prometheus read ends the item as ci_infra
A failed read of the alerting rules, of the instant result or of the 7-day range, an unset `prometheus.url`, and a reply whose `status` is not `success` or whose body is not JSON, MUST end the item with the failure class `ci_infra` and write no plan, no agent input and no branch.

#### Scenario: A Prometheus reply that is an error
- **WHEN** a recorded rules reply, instant reply or range reply answers with an HTTP error status
- **THEN** `prepare` exits 75, the item records the class `ci_infra`, and the run writes no `work/input.json`, no branch and no pull request

#### Scenario: A Prometheus reply that is not JSON
- **WHEN** the rules endpoint answers with the body `<html>sign in</html>` and the content type `text/html`
- **THEN** the item records the class `ci_infra` and the run writes no plan

#### Scenario: A reply whose status is not success
- **WHEN** the instant reply holds the status `error` with the error text `parse error`
- **THEN** the item records the class `ci_infra` and the run writes no plan

#### Scenario: An unset Prometheus URL
- **WHEN** `prometheus.url` is unset and `prepare` runs for an alert issue that reaches the agent phase
- **THEN** the item records the class `ci_infra` with a message that names `prometheus.url`, and the run writes no plan

### Requirement: The Prometheus text of the stage input is bounded
`prepare` SHALL keep at most `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES` series and at most `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS` characters in the Prometheus text of all the rules together, and SHALL mark the text as truncated when a reply holds more of either.

#### Scenario: A reply with more series than the limit
- **WHEN** a recorded instant reply holds more series than `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES`
- **THEN** the task of the agent holds at most `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES` series and states that the text is truncated

#### Scenario: Two rules share the series limit
- **WHEN** a recorded rules reply holds two alerting rules with one name, and the instant reply of each holds series
- **THEN** the text of both rules together holds at most `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES` series and states that the text is truncated

#### Scenario: The limit removes every series of a second rule
- **WHEN** a recorded rules reply holds two alerting rules with one name, the first rule fills the series limit and the second rule holds a series
- **THEN** the task of the agent does not state that the expression of the second rule returned no series, and states that the limits removed each series of that expression

#### Scenario: A reply with more characters than the limit
- **WHEN** a recorded reply holds series whose text is longer than `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS` characters
- **THEN** the Prometheus text of the task of the agent is at most `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS` characters and states that the text is truncated

#### Scenario: A reply that fits the limits
- **WHEN** a recorded reply holds one series and fewer characters than the limit
- **THEN** the stage input holds the text and marks it as not truncated

### Requirement: The Prometheus text of the stage input is masked
`prepare` SHALL put the Prometheus text through `mask_secrets` of `src/devops_cli/security/sanitizer.py` before it writes the stage input.

#### Scenario: A secret-looking label value
- **WHEN** a recorded instant reply holds a label value that matches a secret pattern of `mask_secrets`
- **THEN** the stage input and the task of the agent hold the masked value and hold no secret

### Requirement: The agent phase receives no Prometheus URL
The stage input and the task of the agent MUST hold no Prometheus URL and no Prometheus credential, and the agent phase MUST NOT call the Prometheus HTTP API.

#### Scenario: The agent phase with the prepare result
- **WHEN** the task of the agent is built from a stage input that `prepare` wrote with a Prometheus URL set
- **THEN** the task holds neither the Prometheus URL nor `DEVOPS_CLI_PROMETHEUS_URL`, and the recorded Prometheus client receives no request after `prepare` returns

### Requirement: The stage task holds the series of the alert rule
The task of the agent SHALL hold each series label set that the stage input holds and SHALL state that the plan MUST NOT return the item for a live read of a series that the stage input holds. When the text is truncated, the rule SHALL cover only the series that the text shows, because the limit removed the other series. The task SHALL state that a maximum and a minimum cover only the samples for which the condition of the expression was true.

#### Scenario: A stage input with one held series
- **WHEN** the stage input holds one Prometheus series with the labels `alertname="PintRuleProblem", instance="pint-1"`
- **THEN** the task of the agent holds that label set and holds the rule that the plan MUST NOT return the item for a live read of a series that the stage input holds

#### Scenario: A truncated stage input
- **WHEN** the text of the stage input is truncated
- **THEN** the task of the agent holds the rule that the plan MUST NOT return the item for a live read of a series that the text shows, and states that a series that the limit removed can need a live read

#### Scenario: The meaning of the maximum and the minimum
- **WHEN** the task of the agent holds the series of an expression with a threshold
- **THEN** the task states that the maximum and the minimum cover only the samples for which the condition of the expression was true

#### Scenario: A rules reply with no rule of the alert
- **WHEN** the stage input holds no Prometheus series
- **THEN** the task of the agent holds no series label set and no rule against returning the item for a live read of a series

### Requirement: A quoted text in a capture command is no test path
`publish` SHALL refuse a capture command that reads a test of the repository only when a word of the command is a path under `tests/`. A quoted text that holds a space SHALL be no path. A file that a redirect or `tee` writes SHALL not count.

#### Scenario: A test path inside a quoted text
- **WHEN** the line `Sample source:` holds a command of the parsed tool with the argument `'cd /work && pytest -q tests/x.py'`
- **THEN** `publish` pushes the branch of the plan

#### Scenario: A path under tests as an argument
- **WHEN** the command has the option `--file ./tests/fixtures/kilo.jsonl`
- **THEN** `publish` records `plan_defect`

### Requirement: The repair of the agent phase holds the findings of the text
The agent phase SHALL run `text_findings`, the checks of `publish` that need no request, on each plan that it checks. The one repair SHALL hold each finding together with the confirmed defects. The agent SHALL get the findings also when the reviewer finds no defect and when the reviewer fails. When that repair stops, the patch SHALL hold the edits of the agent, because `publish` refuses the plan that the check read.

#### Scenario: A plan with no verdict line
- **WHEN** the plan holds no `Premise verdict:` line and the check confirms no blocking defect
- **THEN** the agent gets that finding in one more run, and the patch holds the repaired plan

#### Scenario: A finding and a defect
- **WHEN** the plan holds no `Premise verdict:` line and the check confirms a blocking defect
- **THEN** the agent gets both in the same run, and the log line counts 2 defects

#### Scenario: The reviewer fails for a plan with a finding
- **WHEN** a model call of the check fails and the plan holds no `Premise verdict:` line
- **THEN** the agent gets the finding in one more run, and the log line names the type of the error and the result of the repair

#### Scenario: A plan with text like a secret
- **WHEN** a file of the plan holds an example URL with a password and the check confirms no blocking defect
- **THEN** the agent gets the file, the line and the label of that text in one more run, and not the text itself

#### Scenario: A repair with a finding stops
- **WHEN** the agent removes a text like a secret, and then a model call fails or the repair ends with no check of its edits
- **THEN** the patch holds the plan without that text

### Requirement: The stage Job needs a phase and a run folder
`devops roadmap stage --job-item <n> --confirm` SHALL take `--phase prepare|agent|publish` and `--work <folder>`. A phase SHALL need `--job-item`, `--confirm` and `--work`. The command SHALL refuse a call with no `--phase`. The command SHALL refuse `--source` with `--phase agent` and with `--phase publish`.

#### Scenario: A phase with no run folder
- **WHEN** `devops roadmap stage --job-item 1 --confirm --phase agent` runs with no `--work`
- **THEN** the command exits 1, names `--work` and runs no phase

#### Scenario: A source for publish
- **WHEN** `devops roadmap stage --job-item 1 --confirm --phase publish --work <folder> --source <clone>` runs
- **THEN** the command exits 1, names `--source` and runs no phase
