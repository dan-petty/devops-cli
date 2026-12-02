## ADDED Requirements

### Requirement: A CI infrastructure failure posts a comment and waits
When the failure is classified as `ci_infra`, the step SHALL post one comment explaining the infrastructure failure and return status `wait`.

#### Scenario: A CI infrastructure failure waits
- **WHEN** a check fails due to CI infrastructure issues
- **THEN** the step posts a comment, records result wait, and stops

### Requirement: The command repairs a failed check with one agent run
With `--confirm`, `devops roadmap step fix-checks` SHALL refuse to run outside a runner Job. In a runner Job it SHALL clone the head branch, rebase onto main and run one agent on the model of `ai.tasks.fix_checks` with the failed check. The fix SHALL be one commit of the bot on the judged head, or, for a rebased branch, one commit on main with the work of the branch and the fix. `publish` SHALL push with a lease on the judged head and return `repaired`.

#### Scenario: A failed check ends repaired
- **WHEN** the command runs with `--confirm` on a bot pull request with a failed check, and the agent commits a change
- **THEN** the step returns `repaired`, and the head branch on `origin` has one new commit

#### Scenario: The command refuses to repair outside a runner Job
- **WHEN** the command runs with `--confirm` in a process that is not a runner Job
- **THEN** the command exits 1 and reads no pull request

#### Scenario: A push whose lease breaks is refused
- **WHEN** another writer moves the head branch on `origin` after the judgment and before the push
- **THEN** the push fails, the commit of the other writer stays, and the step records no repair

#### Scenario: The checkout refuses a missing head branch or another judged head
- **WHEN** `origin` holds no head branch of the pull request, or `open_checkout` is called with a judged head other than the branch tip
- **THEN** `open_checkout` raises `RoadmapImplementError` before any agent runs (and `prepare_round` skips a moved remote tip via `Repair step skips a moved head`)

#### Scenario: A branch behind main
- **WHEN** main gets a new commit after the branch point, and the agent commits a change
- **THEN** the step returns `repaired`, and one commit follows the tip of main

#### Scenario: A branch behind main with no fix
- **WHEN** the agent of a rebased branch adds no commit
- **THEN** the step returns `rebased`, and the new head holds the tip of main

#### Scenario: A rebase conflict that no rule settles
- **WHEN** main changes a source file that the branch also changes
- **THEN** the step returns `stopped` with a reason that names the file, sends no model request and pushes nothing

#### Scenario: A lease that moved after a rebase
- **WHEN** another writer moves the head branch after the rebase and before the push, and GitHub then gives the moved head
- **THEN** the step returns `skipped` with the reason `Head has moved: the lease refused the push`

### Requirement: The comment of a pushed repair names its files
After the push of a repair, the step SHALL upsert its marked comment for the check. The comment SHALL name the warnings about the repository and each file of the repair, masked and in a fenced block. The commit of a rebased branch holds all its work, so its comment SHALL name no file.

#### Scenario: The files of a repair
- **WHEN** the step pushes a repair that changes `src/sample.py`
- **THEN** the comment of the step names the file

## MODIFIED Requirements

### Requirement: The limits of a fix Job nest under the cap
The deadline of a fix Job SHALL be `roadmap.implement.step_time_limit_seconds` plus 1800 s. The Service SHALL refuse to build the Job when the order request < command < step < deadline <= 14400 s breaks, or when the deadline is less than 300 s above the step.

#### Scenario: The defaults and the cluster values nest
- **WHEN** the deadline is computed from the code defaults or from the values of `k8s/devops/configmap.yaml`
- **THEN** request < command < step < deadline <= 14400, and the deadline is at least 300 s above the step

#### Scenario: A deadline above the cap is refused
- **WHEN** the step limit gives a deadline above 14400 s, or the command limit is not below the step limit
- **THEN** the Service raises a configuration error that names the setting

### Requirement: The repair runs as the phases prepare, agent and publish
With `--confirm`, `devops roadmap step fix-checks` SHALL take `--phase prepare|agent|publish|all`, with `all` by default and `--work` for each other phase. `prepare` SHALL judge the round and clone with git and GitHub calls only, and leave no credential in `work/`. The agent phase SHALL make no GitHub call. `publish` SHALL check the claim, publish the patch, and write the record and the comment of the round.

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
`publish` SHALL check the state of `prepare` against the live pull request: the repository, the pull request, the head branch, the item and the judged head. It SHALL push to the live head branch of the repository on GitHub with a lease on the judged head, as the bot, with the workflow files that it reads from the merged plan. The state file SHALL name no URL. A separate `publish` SHALL take the check from the failed checks of the judged head.

#### Scenario: A fixer that rewrites the state file in one process
- **WHEN** an agent of `--phase all` writes another branch, author and workflow rule over the state file of its run
- **THEN** `publish` pushes to the head branch of the pull request as the bot, with the workflow files of the merged plan

#### Scenario: A state file with another branch between separate phases
- **WHEN** the state file names a head branch other than the head branch of the pull request
- **THEN** `publish` returns `stopped` and pushes nothing

#### Scenario: A fixer that rewrites the origin of the clone
- **WHEN** an agent sets `remote.origin.url` of the clone to another repository, with `--phase all` or with separate phases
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

### Requirement: Publish takes only the enums of the outcome
`publish` SHALL take the result of `outcome.json` from the enum of the step only: `repaired` or `rebased` with a patch, and `failed` or `stopped` with none. Each other outcome SHALL raise `PhaseOutputError` and push nothing. The reason of the agent SHALL reach the report masked and on one line.

#### Scenario: An outcome outside the enums
- **WHEN** `outcome.json` names the result `ready`, or holds a key outside the model
- **THEN** `publish` raises `PhaseOutputError` and pushes nothing

### Requirement: Fix-checks result line carries repair tokens
The agent phase SHALL record `tokens` in `AgentOutcome.counts`, `FixChecksReport.to_json` SHALL include `tokens` when set and omit it when `None`, and `fix_checks_row._report` SHALL log `tokens=<n>` on the `roadmap job result:` line when present so `devops roadmap eval grades` reports efficiency for `fix_checks`.

#### Scenario: Model repair logs tokens through phases, report, and grades
- **WHEN** a run ends with 123 tokens
- **THEN** `FixChecksReport.to_json()` contains `"tokens": 123` and the result line holds `tokens=123`

## REMOVED Requirements

### Requirement: Tier 1 resolves deterministic check failures with zero model calls
**Reason**: The step has no deterministic fixer and no scope check: one agent run repairs the check (#8040).
**Migration**: None.

### Requirement: Tier 2 repairs failures within plan scope using a model
**Reason**: The step has no deterministic fixer and no scope check: one agent run repairs the check (#8040).
**Migration**: None.

### Requirement: The repair scope takes the failed files that the rebased change causes
**Reason**: The step has no deterministic fixer and no scope check: one agent run repairs the check (#8040).
**Migration**: None.

### Requirement: The model fix of one run has a cap of new tokens
**Reason**: The usage limits of the run replace the token budgets, the time limits and the extension (#8040).
**Migration**: None.

### Requirement: CI infrastructure failures post a comment and wait
**Reason**: The requirement `A CI infrastructure failure posts a comment and waits` replaces it (#8040).
**Migration**: None.

### Requirement: The command repairs a failed check in a runner Job
**Reason**: The requirement `The command repairs a failed check with one agent run` replaces it (#8040).
**Migration**: None.

### Requirement: A comment names the files of a pushed repair
**Reason**: The requirement `The comment of a pushed repair names its files` replaces it (#8040).
**Migration**: None.
