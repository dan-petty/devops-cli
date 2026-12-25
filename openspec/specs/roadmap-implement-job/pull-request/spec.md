# roadmap-implement-job/pull-request Specification

## Purpose
The branch and the pull request of an implement item: the commits and their titles, the pushes of `publish`, the rewrite of the pull request, and the end of the run at the draft.

## Requirements

### Requirement: A publish that runs again keeps the draft of the run
`publish` SHALL record the draft of a new branch in `implement.pr` at once. A `publish` of the same run that runs again SHALL take the draft from the record, or update the open draft of the branch that the App opened, and open no second draft. An open pull request of the branch that another account opened SHALL stop the item, with no write to it and no delete of the branch. When GitHub refuses the draft, `publish` SHALL delete the branch only when the run made it: `prepare` found no branch.

#### Scenario: A publish that ended after the draft
- **WHEN** `publish` pushed the new branch and opened the draft, and its Job ended before the end of the run, and `publish` runs again
- **THEN** it takes the draft from `implement.pr`, opens no second draft and deletes no branch

#### Scenario: A publish that died before it recorded the draft
- **WHEN** the first `publish` opened the draft, and its Job ended before the mark `implement.pr`
- **THEN** the next `publish` finds the open draft of the branch, opens no second draft and keeps the branch

#### Scenario: A pull request of a person on the branch
- **WHEN** the first `publish` pushed the new branch and its Job ended before the draft, and a person then opened a pull request on the branch
- **THEN** the next `publish` stops the item, writes nothing to that pull request, opens no draft and keeps the branch

### Requirement: One function decides when a draft pull request is ready
`draft_readiness` SHALL take a draft pull request, its kind (stage plan, implement, agent or person), its recorded item, its check runs and its change folder, and SHALL answer ready, wait or refuse with a reason. A stage plan is complete when its title summary and its body are not placeholders. An implement pull request is complete when every task of `tasks.md` is ticked and the change is archived. An agent's or a person's pull request is complete when its author says so.

#### Scenario: An incomplete implement pull request is refused
- **WHEN** the function reads a pull request of kind implement whose change has one unticked task
- **THEN** it answers refuse and the reason names the count of unticked tasks

#### Scenario: A complete plan with passing checks is ready
- **WHEN** the function reads a pull request of kind stage plan whose title summary and body are not placeholders and whose check runs all passed
- **THEN** it answers ready

#### Scenario: A stage plan with a placeholder title summary is refused
- **WHEN** the function reads a pull request of kind stage plan whose title is `docs(spec): plan #3321 x` and whose body is not a placeholder
- **THEN** it answers refuse and the reason names a placeholder summary

#### Scenario: A stage plan with a placeholder body is refused
- **WHEN** the function reads a pull request of kind stage plan whose title summary is not a placeholder and whose body is `x`
- **THEN** it answers refuse and the reason names a placeholder body

#### Scenario: An author's pull request waits for the author
- **WHEN** the function reads a pull request of kind person or agent whose author has not said that it is complete
- **THEN** it answers wait

#### Scenario: Checks decide after completeness
- **WHEN** the function reads a complete pull request with one failed check, and another with one running check
- **THEN** it answers refuse for the first and wait for the second

#### Scenario: An extra check can refuse
- **WHEN** a test gives the function an extra check that refuses
- **THEN** it answers refuse with the reason of that check, even for a complete pull request with passing checks

### Requirement: The kind of a pull request comes from the record of its item
The kind SHALL come from the item that the head branch `<type>/<issue>-<slug>` names. The claim `owner/agent` SHALL give agent and `owner/human` SHALL give person. Else `implement.pr` equal to the pull request SHALL give implement, and `stage.pr` equal to it SHALL give stage plan. A pull request with no such item SHALL be a person's.

#### Scenario: The four kinds
- **WHEN** four items hold `implement.pr`, the claim `owner/agent`, `stage.pr` and no record of the pull request
- **THEN** their kinds are implement, agent, stage plan and person

#### Scenario: A claim beats the record
- **WHEN** an item holds `stage.pr` of the pull request and the claim `owner/agent`
- **THEN** the kind is agent

#### Scenario: A branch with no issue
- **WHEN** the head branch is `release-please--branches--main`
- **THEN** no item is read and the kind is person

### Requirement: The pull request gets the labels of the new title
For each pull request, after the job sets the title and the body, it SHALL add the `type/*` and `scope/*` labels that the new title gives, as `.github/labels.yml` on the default branch declares them. It SHALL remove each such label that the pull request holds, that the old title gave and that the new title does not give. A label of a person SHALL stay. A label that fails SHALL be named in a comment on the pull request and SHALL NOT stop the item. Rejected credentials SHALL stop it.

#### Scenario: A Staged item changes type and scope
- **WHEN** the pull request holds `type/docs` and `scope/spec` for the title `docs(spec): plan #1 keep every comment` and the job sets `fix(roadmap): the job drops a comment`
- **THEN** the pull request holds `type/bug` and `scope/roadmap` and holds neither `type/docs` nor `scope/spec`

#### Scenario: The labels of the old title are not held
- **WHEN** the pull request holds no label and the job sets a new title
- **THEN** the pull request holds the labels of the new title, and the job sent no request that removes a label

#### Scenario: A label of a person stays
- **WHEN** a person added `scope/ai` to the pull request and neither title gives it
- **THEN** the pull request still holds `scope/ai`

#### Scenario: A Planned item
- **WHEN** the job opens the draft of a Planned item with the title `fix(roadmap): the job drops a comment`
- **THEN** the pull request holds `type/bug` and `scope/roadmap`, and the job sent no request that removes a label

#### Scenario: A label is refused
- **WHEN** GitHub refuses `type/bug` for the pull request
- **THEN** a comment on the pull request names `type/bug` and the reason, and the run ends at the draft as it does without the failure

#### Scenario: A dry run
- **WHEN** `devops roadmap implement --dry-run` runs
- **THEN** the plan lists the read of the pull request, the read of `.github/labels.yml`, the request that adds a label and the request that removes one, and the run makes no request

### Requirement: A pull request answer holds the title and the body
`PullStatus` SHALL hold the `title` and the `body` of the pull request, with empty defaults, and `get_pull_status` SHALL fill them from the answer of the pull request.

#### Scenario: A stage plan draft is read
- **WHEN** `read_draft` reads a stage plan pull status with title `docs(openspec): plan #3321 x` and body `x`
- **THEN** `draft.pull.title` is the title and `draft.pull.body` is the body

### Requirement: The summary of the delivery title comes from the plan
The summary of the title SHALL be `## Summary` of the proposal, else the plan summary (the text after `docs(spec): plan #<issue>` or `docs(openspec): plan #<issue>` in the subject of the commit that adds `proposal.md`, without a final `(#<pull>)`), else the first item of `## What Changes`. The job SHALL use the summary of the title of the issue when no source gives one, or when the pull request form refuses the title with it.

#### Scenario: A Planned item
- **WHEN** the commit on `main` that adds the change folder of item 1 has the subject `docs(openspec): plan #1 Keep the last comment of a thread (#4)`, and the proposal has no `## Summary`
- **THEN** the title of the pull request is `fix(roadmap): Keep the last comment of a thread`

#### Scenario: No plan title
- **WHEN** no source gives a summary, and the title of the issue is `fix(roadmap): the job drops a comment`
- **THEN** the title of the pull request is `fix(roadmap): the job drops a comment`

#### Scenario: A plan summary that the form refuses
- **WHEN** the summary of the plan has 64 characters
- **THEN** the title of the pull request is the title of the issue, and the job does not stop the item

### Requirement: The job records the summary of the plan once
`prepare` SHALL record the summary of the plan in `implement.plan_summary` once, and a later Job SHALL take it from the record, because a push of `publish` puts the plan inside a commit of the bot. A title with the summary of the plan that holds a closing keyword SHALL give way to the summary of the title of the issue, because a squash merge puts the title in the subject. A title of the issue with a closing keyword SHALL stop the item before the push.

#### Scenario: A later Job of a Staged item
- **WHEN** the first Job of a Staged item stopped and pushed its work, and the next Job finishes the change
- **THEN** the title of the pull request is still the title with the summary of the plan

#### Scenario: A plan summary with a closing keyword
- **WHEN** the summary of the plan is `Fixes #4 in the job`
- **THEN** the title of the pull request is the title of the issue

#### Scenario: A title of the issue with a closing keyword
- **WHEN** the summary of the plan holds a closing keyword, and the title of the issue holds `closes #2336`
- **THEN** the item stops before the push, and `origin` keeps the branch as it was

### Requirement: Type label follows title
The implement job SHALL set the pull request's `type/*` label from the delivery title and remove any stale `type/*` label.

#### Scenario: A test-only plan on a `type/infra` issue
- **WHEN** the implement job updates a pull request whose current title is `perf(roadmap): cache registry_table in stage eval replay` and the delivery title is `test(roadmap): pin a single registry read`
- **THEN** the pull request has `type/test` and does not have `type/infra`

### Requirement: The run ends at the draft pull request
After the job sets the title and the body of the draft and comments the run, it SHALL ask `draft_readiness` with no check runs, and a refusal SHALL stop the item at the step `ready`. Then it SHALL end the run: it SHALL record `implement.result` as `drafted`, the pull request, the commit and the spend, set Status to In Review, and comment the spend on the item. The job SHALL NOT watch the checks, run `gh pr ready` or merge.

#### Scenario: The end of a run
- **WHEN** the run commits the work with each task ticked and the change archived
- **THEN** the draft holds the final title and body, `gh pr ready` ran never, `implement.result` is `drafted`, and the Status is In Review

#### Scenario: A draft that the readiness function refuses
- **WHEN** the run leaves the change not archived
- **THEN** the item is Blocked at the step `ready`, and the record holds no `implement.result` equal to `drafted`

### Requirement: The option skips the rebase of the agent phase
`devops roadmap implement` SHALL accept a `--no-rebase` option. With it, `prepare` records no rebase in the inputs of the agent phase, the agent phase makes no rebase, and the base of the patch is the tip of the pushed branch, or the tip of the default branch for a new branch. The agent phase SHALL take the choice of `prepare`, so its base and its patch agree.

#### Scenario: The option skips the rebase
- **WHEN** a runner Job runs `roadmap implement --repo <owner/name> --item 7 --confirm --no-rebase` in a real repository whose `origin/main` holds a commit that the branch lacks
- **THEN** the agent phase runs no `git rebase`, and `publish` puts the work of the run on the old tip of the branch with a lease on it

### Requirement: The job writes the title and the body of the draft
Right before it pushes, the job SHALL set the title and the body of a draft that exists, with `build_body` for the body: the `## What Changes` text of the `proposal.md` first, the `## Why` text second, `Closes #N`, and `Change:` with the change folder in a code span. A draft of a new branch SHALL get the same title and body after its first push.

#### Scenario: The body
- **WHEN** the job finishes the change of item 7 and the proposal holds both `## What Changes` and `## Why`
- **THEN** the body of the pull request starts with the `## What Changes` text, holds the `## Why` text after it, holds `Closes #7` before the `Change:` line, and ends with the `Change:` line of the change folder

#### Scenario: A change that is not archived
- **WHEN** the run leaves the change folder active
- **THEN** the `Change:` line names `openspec/changes/<change>/`

#### Scenario: A why that closes an issue
- **WHEN** the `## Why` holds a closing keyword for an issue, or the proposal has no `## Why` text
- **THEN** the body holds the title of the issue as its text

#### Scenario: A refused body stops the item
- **WHEN** the section texts and the title of the issue are both refused
- **THEN** the job stops the item with the class `refused_reply` and sends no `PATCH` of the pull request

### Requirement: A Planned item gets a new branch for its agent
For a Planned item the job SHALL make the branch `<type>/<issue>-<slug>` at `origin/<default branch>`. The type is the Conventional Commit type of the title of the item, and the slug is the one of the change folder. The job SHALL run its agent on the change, as it does for a Staged item.

#### Scenario: A Planned item
- **WHEN** a Planned item has a change on `origin/main`, and the run commits the work and archives the change
- **THEN** `origin` holds the new branch with one commit of the bot, GitHub received one draft pull request whose body starts with `Closes #<issue>`, `implement.result` is `drafted`, and the Status is In Review

### Requirement: A Planned item gets a draft at its first push
`publish` SHALL push the new branch of a Planned item with an empty lease, so the push fails when the branch exists, and SHALL open a draft pull request into the default branch at once. The first body SHALL hold the closing keyword of the delivered issue once (`Closes #<issue>`) and no other closing keyword. `publish` SHALL record the pull request. A stop SHALL push nothing and open no draft.

#### Scenario: A run with no commit
- **WHEN** the agent of a Planned item makes no commit
- **THEN** `origin` holds no branch for the item, no pull request opened, the Status is Blocked, and `implement.stopped` names the step of the agent

#### Scenario: A draft that GitHub refuses
- **WHEN** GitHub refuses the draft pull request after the push
- **THEN** `publish` removes the branch from `origin` with a lease on its push, stops the item, and the record holds no pull request

### Requirement: The agent phase rebases once before the agent
The agent phase SHALL rebase once, before the agent starts, onto the tip of the default branch that `prepare` recorded, when `prepare` chose a rebase. At a stop on generated documents or `uv.lock` only, it SHALL take the side of the default branch by the stage of the index, run `uv lock` for the lock file, and name the taken files in the task of the agent. Another stop, or a settle that fails, SHALL abort the rebase and stop the item with the class `conflict`.

#### Scenario: A main that moved
- **WHEN** `main` gains a commit before the Job starts
- **THEN** the pushed branch on `origin` holds that commit

#### Scenario: A generated document that conflicts
- **WHEN** the branch and `main` change a generated document
- **THEN** the rebase takes the document of `main`, and the task of the agent names it

#### Scenario: A conflict that no rule settles
- **WHEN** `main` changes a source file that the branch changed
- **THEN** the item stops with the class `conflict`, the comment names the conflicting path, and `origin` keeps the item branch as it was

### Requirement: The delivery title takes the type of the changes and fits the first line
The job SHALL set the delivery title with the type of the changed paths, the scope of the issue and the summary of the plan or of the issue. It SHALL take the summary of the issue when the other title does not fit 72 characters or holds a closing keyword. It SHALL drop the scope when the target repository declares no `scope/<scope>` label and the scope is not `ci`, `deps`, `docs`, `main` or `spec`. A title that has no type, does not fit with no scope or closes an issue SHALL stop the item.

#### Scenario: A test-only change
- **WHEN** the staged plan changes only paths under `tests/` and the issue title starts with `perf(roadmap):`
- **THEN** the title starts with `test(roadmap):`

#### Scenario: A proposal with a summary
- **WHEN** the archived proposal has a `## Summary` section whose first line is `pin a single registry read` and the changed paths are test-only
- **THEN** the title is `test(roadmap): pin a single registry read`

#### Scenario: A proposal without a summary
- **WHEN** the proposal has no `## Summary` section and its first `## What Changes` bullet is `- Add two regression tests`
- **THEN** the summary of the title is `Add two regression tests`

#### Scenario: A Staged item with a plan title
- **WHEN** the title of the issue is `fix(roadmap): the job drops a comment` and the commit of the staged branch that adds the change folder has the subject `docs(spec): plan #1 Keep the last comment of a thread`
- **THEN** the title of the pull request becomes `fix(roadmap): Keep the last comment of a thread`

#### Scenario: A plan summary that does not fit
- **WHEN** the title with the summary of the plan has more than 72 characters
- **THEN** the title takes the summary of the issue

#### Scenario: A title that commitizen refuses
- **WHEN** the title of the issue has no Conventional Commit type, or its summary does not fit with no scope
- **THEN** the job stops the item, and the title of the pull request is not written

#### Scenario: An undeclared scope
- **WHEN** `_title` reads the item title `fix(test): mock HTTP in IPv6 zone probe test`, the changed paths under `tests/` and the label names of a `.github/labels.yml` that declares no `scope/test`
- **THEN** the title is `test: mock HTTP in the IPv6 zone probe test`

#### Scenario: A declared scope
- **WHEN** `_title` reads the item title `fix(roadmap): keep the delivery scope` and the label names of a `.github/labels.yml` that declares `scope/roadmap`
- **THEN** the title is `fix(roadmap): keep the delivery scope`

#### Scenario: A special scope
- **WHEN** `_title` reads an item title with the scope `spec` and the label names of a `.github/labels.yml` that declares no `scope/spec`
- **THEN** the title keeps the scope `spec`

### Requirement: Marked runs take title from revised proposal first
When `ImplementState.plan_older` is true, `_describe` SHALL resolve the PR title summary from `## Summary`, then `## What Changes`, using `implement.plan_summary` only when neither section yields one.

#### Scenario: Revised proposal with What Changes and no Summary
- **WHEN** `_describe` runs on a marked item whose proposal has `## What Changes` and no `## Summary`
- **THEN** the PR title uses `## What Changes` instead of `implement.plan_summary`

### Requirement: A defects record holds the draft
`draft_readiness` SHALL answer refuse, with a reason that names the lens, for a draft pull request whose current head has an open `defects` review record.

#### Scenario: Draft readiness of a head with a defects record
- **WHEN** a test calls `draft_readiness` for a complete implement draft whose current head has a `defects` review record of the lens `challenger`
- **THEN** `draft_readiness` answers refuse, and the reason names `challenger`

### Requirement: An older record does not hold the draft
`draft_readiness` SHALL ignore a review record whose head is not the current head of the draft.

#### Scenario: Draft readiness of a head with only a stale defects record
- **WHEN** a test calls `draft_readiness` for a complete implement draft whose only `defects` review record names an older head
- **THEN** `draft_readiness` answers ready, as it does for a draft with no review record

### Requirement: A later clean record removes the hold
`draft_readiness` SHALL remove the hold when the same lens has a later `clean` review record for the current head than its latest `defects` record.

#### Scenario: Draft readiness after a clean record of the same lens and head
- **WHEN** a test calls `draft_readiness` for a draft whose current head has a `defects` record of a lens and a later `clean` record of the same lens
- **THEN** `draft_readiness` answers ready

### Requirement: No review record keeps today's readiness
`draft_readiness` SHALL answer ready for a complete implement draft whose head has no review record.

#### Scenario: Draft readiness with no review record
- **WHEN** a test calls `draft_readiness` for a complete implement draft whose head has no review record
- **THEN** `draft_readiness` answers ready

### Requirement: The body shortens two over-limit sections in whole units
When the `## What Changes` and `## Why` texts together exceed `BODY_MAX_CHARS`, the job SHALL drop whole trailing list points or sentences, first of `## Why` and then of `## What Changes`, and SHALL cut no sentence and no code span. Each section SHALL keep one unit when one of each fits; else the body SHALL hold `## What Changes` alone, or `## Why` alone when no unit of `## What Changes` fits. The length of a section SHALL NOT stop the item.

#### Scenario: Sections longer than the limit
- **WHEN** the combined text of `## What Changes` and `## Why` is longer than `BODY_MAX_CHARS`
- **THEN** the body holds at most `BODY_MAX_CHARS` characters of those texts, holds complete list points or sentences from each section, and is not the title of the issue

#### Scenario: No whole unit of the why fits
- **WHEN** one whole list point or sentence of each section does not fit together in `BODY_MAX_CHARS`
- **THEN** the body holds the whole list points or sentences of `## What Changes` that fit, and no text of `## Why`

#### Scenario: No whole unit of what changes fits
- **WHEN** the first list point or sentence of `## What Changes` is longer than `BODY_MAX_CHARS`
- **THEN** the body holds the whole list points or sentences of `## Why` that fit, and no text of `## What Changes`

#### Scenario: No whole unit of the two sections fits
- **WHEN** the first list point or sentence of each section is longer than `BODY_MAX_CHARS`
- **THEN** the body of the pull request holds the title of the issue as its text, and a WARNING log record names the sections and the limit

#### Scenario: A section with a code block
- **WHEN** a section holds a fenced block, also one that never closes
- **THEN** the body holds the block as one code span on one line, and the line `Closes #<issue>` stays outside code

### Requirement: A closing keyword in a section falls back to the title with a warning
When the `## What Changes` or `## Why` text holds a GitHub closing keyword, the job SHALL fall back to the title of the issue and SHALL write a WARNING log record that names the section and the closing keyword. A title of the issue with a closing keyword SHALL stop the item with the class `refused_reply`.

#### Scenario: A section with a closing keyword
- **WHEN** a section of the proposal holds a closing keyword such as `Closes #123`
- **THEN** the body of the pull request holds the title of the issue as its text, and a WARNING log record names the section and the closing keyword

#### Scenario: The title of the issue also holds a closing keyword
- **WHEN** a section holds a closing keyword and the title of the issue holds one too
- **THEN** the job stops the item with the class `refused_reply` and sends no `PATCH` of the pull request

### Requirement: A title fallback for a missing section logs its reason
When the `## What Changes` or `## Why` text is missing or empty, the job SHALL fall back to the title of the issue and SHALL write a WARNING log record that names the missing section.

#### Scenario: Proposal missing a section
- **WHEN** the proposal has no `## What Changes` text or no `## Why` text
- **THEN** the body of the pull request holds the title of the issue as its text, and a WARNING log record names the missing section
