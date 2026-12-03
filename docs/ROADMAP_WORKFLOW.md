# The roadmap workflow

This page is the one place that names the steps of an issue's life, from the first report to the release. Other documents link here and do not repeat the steps. The workflow labels of the package are in `src/devops_cli/roadmap/workflow_labels.py`. The modules of the jobs are in the subpackages of `src/devops_cli/roadmap/`, and [the package layout](roadmap/package-layout.md) lists them.

## Purpose

An issue that the roadmap tracks is an Item ([CONTEXT.md](../CONTEXT.md)). Three kinds of actor move an Item through the same eight steps:

- **Service job**: a row of the roadmap Service ([docs/CLUSTER.md](CLUSTER.md#roadmap-service), Roadmap service), or the runner Job that the Service makes.
- **Agentic coder**: an AI agent that works in a worktree of this repository.
- **Person**: a human developer or the owner.

A comment of a Service job or of an agent on an issue gives evidence and its sources. It does not repeat the issue, and it comes once for each change of the facts.

The [agentic jobs guideline](guidelines/agentic-jobs.md) sets how the project builds, measures and tunes the agentic jobs of these steps. [Agentic jobs in devops-cli](#agentic-jobs-in-devops-cli) gives the decisions of devops-cli.

The state of an Item is in labels on its issue ([ADR 0042](adr/0042-issues-labels-and-body-records-hold-roadmap-state.md)). Each actor reads the same labels. Each actor follows the same steps. A person makes the three decisions that no other actor makes: the gates.

## The eight steps

| Step | State after it | Service job | Agentic coder | Person | Gate |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1. Capture | `status/new` | Row `intake` places each candidate ([intake page](roadmap/intake.md), [intake timing](roadmap/intake-timing.md)) | `devops roadmap intake --title "<title>" --body-file <file> --confirm` | The same command, or a new issue on GitHub | None |
| 2. Refine | `status/ready` | Rows `refine` and `alternatives` ([refine page](roadmap/refine.md), [alternatives page](roadmap/alternatives.md)) | `devops roadmap refine --item <number> --confirm` | The same command, and an answer to each open question in the issue | None while the proposal is not ready. Refine sets `status/ready` only on a recorded `alternatives.verdict`, or when the alternatives row is off for the repository; a person's Ready label stays |
| 3. Plan | `status/ready` while the plan pull request is open, then `status/planned` | Row `stage` opens a draft plan pull request ([stage page](roadmap/stage.md)). Row `watch` marks it ready when its checks pass, it holds no `verdict/fix-plan` label, and `draft_readiness` answers ready. Row `fix_plan` repairs a plan that holds the label ([stage page](roadmap/stage.md#the-fix-plan-step)) | Write the change folder `openspec/changes/<issue>-<slug>/` as the first commit of the implementation branch | The same | G1 |
| 4. Claim | One `owner/*` label | Row `implement` sets `owner/service` when it makes a Job | `devops repos worktrees add <issue> --type <type> --slug <slug>` sets `owner/agent`, then `status/in-progress` when the Status moves forward | `devops roadmap claim <number> --as human --confirm` | None |
| 5. Implement | `status/in-progress` | The runner Job runs one agent on the change of the Item ([implement page](roadmap/implement.md)) | Tests first, then code, in a draft pull request made with `devops pr create` | The same | None |
| 6. Verify | `status/in-review` | The runner Job ends when the draft holds the final title and body (#6559). In mode `on` of `roadmap.fix_checks.mode`, the watch row runs the ready path of the step `fix-checks`, which asks the readiness function before it marks the draft ready, and starts a fix-checks Job for an unclaimed bot pull request with a failed check whose name gives `test`, `lint` or `types`. For an unclaimed bot pull request with a conflict, the watch row starts a `fix-conflict` Job in `roadmap.fix_conflict.mode` `plan` or `on` (#5028). In each other case it stops the item: another failed check, a cancelled check, an unhandled conflict, a fix Job that ended with no repair, or another mode | `devops pr monitor <pr_number>`, then `devops pr ready <pr_number>`, which asks the same function | The same | None |
| 7. Review and merge | The issue is closed | None | None | Review, then merge | G2 |
| 8. Release and learn | The release is out | Row `release_comments` comments `Released in <version>` and `Live since <time>` on each closed issue that the release carries | None | The release pull request merges by itself every 6 hours, or a person merges it. Read the release. File each problem as a new candidate | G3 |

Notes on the table:

- A plan that an agent or a person writes is part of the one pull request that closes the issue. It has no separate gate G1. G1 exists for a plan that the Service stages.
- A person can do every step of an agent or of the Service. A person's claim beats the Service's claim.
- The command `devops roadmap explain <number>` says why the refine job, the stage job and the implement job take an Item or leave it out. It names the first rule that fails for each job, among them the limit `roadmap.stage.planned_limit` on Planned items (the stage job plans only items with the priority `P0-Critical` or `P1-High` while the count is at the limit). For refine it names the wait of the Item. It calls no model and writes nothing. The option `--why` on `devops roadmap stage` and `devops roadmap implement` lists the open Items that the filter does not name.
- The command `devops roadmap follow <number>` shows the run of an Item: the runner Job of its last implement run, then the masked tail of the log of the pod of that Job while the Job runs. It reads the issue once, which is one GitHub request, and sends no other. It reads the log through the Kubernetes API with the kubeconfig of the caller, which needs `get` and `list` on pods and `get` on `pods/log`. An Item with no recorded run is named as never run. It calls no model and writes nothing.
- The command `devops roadmap plan-check <pull-request>` runs the stage gates and the checks of the pull request on a plan pull request that already exists. It calls no model and writes nothing. The job `Plan Check` of `pr-checks.yml` runs it on each plan pull request of the Service, as an advisory check. [The plan-check page](roadmap/plan-check.md) tells what it checks.
- The command `devops roadmap plan-recheck` judges each change folder on the default branch again and gives it one result: `ok`, `rewrite`, `new-plan`, `delivered` or `cleanup`. Each refusal names its gate. With `--branch <ref>`, it compares the folders of a branch with the default branch and marks each refusal that the branch adds as a case to review. It judges less than the stage job, and the page lists what it leaves out. Before it judges a plan, it applies a mechanical rewrite in memory (a `Verification:` line, a bare name for a sample path, a `design.md` stub), and a plan gets `rewrite` only when the rewritten plan passes every check. It calls no model. It writes nothing, unless you give `--confirm` with `--source`: then it writes the rewritten files of the `rewrite` folders to that checkout and makes no commit. The implement job takes each merged plan that `openspec validate` passes, and `devops roadmap explain` names the reason of a plan that it leaves out. A new gate on merged plans only reports until this pass has run. [The plan-recheck page](roadmap/plan-recheck.md) tells the results and the policy.
- The command `devops roadmap consolidate` proposes groups of open items that share a root cause. A model proposes and then tries to refute each shortlist of the consolidation job; code checks the answers. The command writes a plan to `.data/roadmap/consolidate/<date>.json` and changes nothing on GitHub. Only `--decline <group-id> --confirm` writes, one mark in the job record of the anchor. [The consolidate page](roadmap/consolidate.md) tells the rules and the plan.
- The command `devops roadmap inbox` lists what waits for a person, in the order of the gates. Each line shows the one command or action that clears it. An agent runs that command for each line that is not a merge, at most 20 lines in one run, and a second agent checks each result ([Agent Steps](../SECURITY.md#agent-steps)). [The inbox page](roadmap/inbox.md) tells what it lists and reads, and [Inbox](#inbox) gives the gauge of its counts and the panel.
- The command `devops repos onboard` onboards a repository in one run: the settings of the baseline, the labels, the template pull request and the Service. [The onboard page](repos/onboard.md) gives its rows and the steps that stay with a person.
- The command `devops roadmap repair` lists the Items that a placeholder reply of a model stalled, and with `--confirm` it sets them back. It leaves each Item that a person set or answered. [The repair page](roadmap/repair.md) tells what it lists and writes.
- The registry `src/devops_cli/roadmap/tools.py` holds the tools of every roadmap job and MCP role. [The tools page](roadmap/tools.md) lists the registry, the holders and the toolsets.
- The command `devops roadmap return <number> --comment "<evidence>" --confirm` sends a leaf Item back to `status/new` when it cannot be built as written. It refuses a tracker (`type/epic` or an item with open sub-issues) and names its open sub-issues and related open issues so agents work them instead.
- Refine moves a part of an Item that cannot be built or decided now to new issues when the rest of the Item is Ready (#2423). [The refine page](roadmap/refine.md) tells how.
- When refine needs a decision from the owner, it posts one owner-question frame for the first open question. The record keys `owner_question.hash` and `owner_question.text` store the question hash and text. An item with the same question hash links to the existing frame. A trusted reply records `owner_question.answer` and resumes the item.
- Each Service job logs one result line for each attempt. [The job success page](roadmap/job-success.md) gives the success ratio of each job, the job grades with the action of each grade, and the 80% rule that a job meets before its caps go down for cost. `devops roadmap eval grades` prints the grade of each job.
- The decision model routes roadmap choices through rules and a resolver chain ([the decision points page](roadmap/decision-points.md), [ADR 0044](adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md)).

## The transitions

Each row is one change of the Status label of an Item. A job never reverts a label that a person set ([ADR 0042](adr/0042-issues-labels-and-body-records-hold-roadmap-state.md)). Every job and command writes the label through one writer, `write_status` in `src/devops_cli/roadmap/status_sync.py` (#5018). It writes the label only when it differs, and reads the issue again after the write. When another writer changed the label in between, the write fails with `ROADMAP_STATUS_LOST`, and the next round derives the Status again. When the label is equal, the writer writes only the marks and the body of its caller. When someone changed the Status since its caller read the item, the writer writes nothing and fails with `ROADMAP_ITEM_CHANGED`, also when the label is equal (#5114). A refine round in the Service skips such an item and does not fail for it, and its next round reads the item again (#5299).

| From state | Event | To state | Actor |
| :--- | :--- | :--- | :--- |
| No state | A candidate is placed by intake | `status/new` | Service job, agentic coder or person |
| `status/new` | Refine finds the Item whole | `status/ready` | Service job, agentic coder or person |
| `status/ready` | Refine finds the proposal not ready: a gap, an open question, a split or a block | `status/new` | Service job |
| `status/ready` or `status/planned` | An agent or a person returns the Item with evidence | `status/new` | Agentic coder or person |
| `status/ready` or `status/new` | The stage job finds a plan pull request that a person closed with no merge | `status/new`, with `stage.rejected` | Service job |
| `status/ready` | The stage job opens a draft plan pull request | `status/ready` | Service job |
| `status/ready` | A person merges the plan pull request (G1) and the Service finds the change folder on the default branch | `status/planned` | Service job |
| `status/ready` or `status/planned` | The Service makes a runner Job for the Item | `status/in-progress` | Service job |
| No state, `status/new`, `status/ready` or `status/planned` | `devops repos worktrees add` claims the Item for an agent. Every `status/blocked` label stays, also one with `implement.stopped` | `status/in-progress` | Agentic coder |
| No state, `status/new`, `status/ready` or `status/planned` | `devops pr create` opens a pull request that closes the Item | `status/in-progress` | Agentic coder or person |
| `status/in-progress` | The runner Job opens or updates the draft with the final title and body, and ends (#6559) | `status/in-review` | Runner Job, or `devops pr ready` |
| `status/in-progress` | The runner Job leaves its Item out at its start, and `implement.result` is `skipped`, for the first 3 such Jobs in a row (#8001) | `status/ready`, or `status/planned` when the plan is on the default branch | Service job |
| No state, `status/new`, `status/ready` or `status/planned` | `devops pr ready` marks a pull request that closes the Item | `status/in-review` | Agentic coder or person |
| `status/blocked`, with `implement.stopped` | `devops pr create` opens a pull request that closes the Item. The Item keeps the stop on record. A `status/blocked` label set manually stays | `status/in-progress` | Agentic coder or person |
| `status/blocked`, with `implement.stopped` | `devops pr ready` marks a pull request that closes the Item. A `status/blocked` label set manually stays | `status/in-review` | Agentic coder or person |
| `status/in-progress` | A step stops, or the Job ends with the Item not finished | `status/blocked`, with `implement.stopped` | Runner Job or Service job |
| `status/blocked`, with `implement.stopped` | An account with write access (the owner, a member or a collaborator) comments `implement: retry` after the stop comment. An agent comments it through the login of the owner | `status/ready`, or `status/planned` when the plan is on the default branch. The same round of row `implement` takes the Item, then it is `status/in-progress` | Agentic coder or person, then Service job |
| `status/blocked`, with `implement.stopped` as `job` | The class in `implement.failure` has the action `retry`, and `implement.continuations` is less than `roadmap.implement.continuations_per_item` | `status/ready`, or `status/planned` when the plan is on the default branch, and `implement.continuations` goes up by 1. The same round of row `implement` takes the Item | Service job |
| `status/blocked`, with `implement.stopped` | The digest in the template of CronJob `devops-cli-runner` is not the digest in `implement.job_digest`, the digest of the Job that stopped, and the class in `implement.failure` has the action `retry`. The class and item limits in `implement.digest_clears` allow a clear | `status/ready`, or `status/planned` when the plan is on the default branch. The same round of row `implement` takes the Item | Service job |
| `status/in-review` | A person merges the pull request (G2) and the issue closes | Closed, with no `status/*` label | Person, then the row `implement` of the Service |
| Closed | The release pull request merges (G3) | Released | Scheduled merge or person, then release-please |
| Any state | An agent or a person sets a `status/*` label manually | That label | Agentic coder or person |

Claims are a second family of labels. An Item has at most one `owner/*` label.

| From state | Event | To state | Actor |
| :--- | :--- | :--- | :--- |
| No owner | The Service makes a runner Job | `owner/service` | Service job |
| No owner | An agent makes a worktree for the issue, or claims it | `owner/agent` | Agentic coder |
| No owner | A person claims the Item | `owner/human` | Person |
| `owner/service` | A person claims the Item | `owner/human` | Person |
| `owner/service` | The Job ends and a round reports it | No owner | Service job |
| `owner/agent` or `owner/human` | A person or an agent runs `devops roadmap release` | No owner. A release of `owner/agent` writes the Status that the Item's facts give, and a release of `owner/human` changes no Status | Person or agentic coder |
| `owner/agent` or `owner/human` | Another actor claims the Item | Refused. The Service takes no claimed Item | Service job, agentic coder |
| Any owner | The issue closes | No owner | The row `implement` of the Service |

A claim of an agent or a person ends a running Job before its push: `prepare` and `publish` check the claim (#3702). The Job pushes nothing and opens no pull request. No job releases the claim of an agent or a person. The facts give Planned when the plan is merged, In Progress while a Job or an open pull request holds the Item, Ready otherwise, and no Status write for a Blocked Item, a closed issue or a Status that a person set.

## Labels and record keys

When the premise probe finds a cited path that the staging commit lacks, the stage job checks the open plans. If the plan of an open item marks that path `(new)`, the job returns the item to New. It records that open item in `refine.blocked_by`. It sets `refine.next_step` to `blocked`. It comments the dependency on the item. It makes no model call for the item.

The premise probe reads a cited class field such as `PullStatus.labels` as a field when the staging commit defines the class. It writes the file and line of the field, or says that the class defines no such field. When the body says that such a field is absent and the commit defines it, the job returns the item to New with the probe line as evidence. It sets `refine.next_step` to `edit`, so a body edit brings the item back to refine. It makes no model call for the item.

An agent or a person who closes a plan pull request with no merge rejects the plan. An agent closes it only when a second agent agrees that the plan cannot hold, and the close comment gives the evidence ([Agent Steps](../SECURITY.md#agent-steps)). The stage job reads the plan pull request of each staged Item and copies the reason to the issue. It returns the Item to New and records the rejection in `stage.rejected`. It deletes the staged branch when only the Service wrote to it. A run that stages the Item again keeps its Status. [The stage page](roadmap/stage.md#a-plan-that-a-person-rejected) tells how.

A pushed branch holds the item: the stage selection leaves it out while `origin` holds its branch. The job stages the item again on that branch when the branch holds one draft pull request whose plan fails the plan check (`check_proposal`), and no review thread of the draft is unresolved. It replaces the plan only when the tip of the branch is the commit that `stage.sha` records, each commit of the branch past the default branch has the App as its author, and the branch changes no path outside the change folder `openspec/changes/<issue>-<slug>/` (#3387). `publish` puts the new plan on the tip of the default branch as one commit, so the files of the old plan go, and pushes it with a lease on the commit that `stage.sha` records. A branch that moved past that commit stops the item, and the job pushes nothing (#6710). It sets the title and the body of the same draft pull request, opens no second pull request, and names the replaced draft in the comment of the item. The record `stage.restage` holds that one re-stage of the text of the item. A plan that fails the check again on the same text holds the item, and the reason of the selection names the failed `check_proposal`. A person's edit of the text starts a new plan, and that plan gets its one re-stage. A draft whose plan passes, a draft with an unresolved review thread and a branch with a commit beyond the plan keep the item held, with the reason that names the pushed branch.

The stage selection leaves out the item while a recorded blocker is open. Refine waits in the same way, until each recorded blocker closes. A closed item and an archived change create no dependency. The stage job also reads a CI job-time limit that the item body states, such as `Tests & Coverage` under 300 s, compares it with the mean of the check's last 20 runs, and returns the item to New with the evidence when the mean is over the limit (#4026). The stage check refuses a plan that creates a path that another open plan also creates. The problem names that item and that path. The plan context lists matching registry and ratchet places that the item cites, with their `path:line`. The stage check refuses a plan that adds a counted item and names no task for the declared path. The stage check refuses a plan that changes a YAML manifest under `k8s/` and leaves out a test file that references the manifest (#3972). A test file references a manifest when it holds the file name of the manifest and the name of its folder, because the test builds the path from those parts. The `paths` gate names each test that the plan leaves out, and the group that changes the manifest lists the test in its `Changes:` line. The stage check also refuses a plan whose behavior group changes an existing module under `src/` and names no existing test of that module (#3414). A test file is a test of a module when it imports the module, or a package whose `__init__.py` imports it, or another module that the plan changes and that imports it (#4467). A test file that holds the name of the module in a string or a path is no test of it. A test file that the plan creates is no existing test. The `paths` gate names the group, the module and the test that the group leaves out, for each such module of the group in one refusal (#5068), so that one repair adds every test. The stage check also refuses a plan whose task adds a parameter, an argument or a keyword to a function and that leaves out a file under `src/` that calls the function (#3307). The check reads a task clause that says parameter, argument or keyword (#4467), or whose added part is one code span in parameter shape, such as `known` or `sampling: CallSampling | None = None` (#4529). A decorator, an option and a constant in capitals are no parameter. `ast` finds the calls, so a class, a longer name and a string are no call (#4467). The stage check also refuses a task group that lists more than 5 paths in `changes`, unless the group is a prefix move whose `changes` holds only the old modules of one prefix move and the modules that the group creates (#3995). Split a larger task group into smaller task groups. The stage check also refuses a plan when a decision, a rejected alternative or a feasibility line that names an internal class in a code span gives no other code span that holds text of that class at the staged commit, and a class that declares no base is read too (#3407). The stage check also refuses a feasibility line that names an earlier reply or that corrects the model, as the line `The earlier reply was wrong` does (#4111). The gate `meta-text` reads the phrases `earlier reply`, `previous reply`, `prior reply`, `this reply`, `the reply above`, `earlier answer`, `previous turn`, `I was wrong`, `I was mistaken`, `I apologize`, `let me correct` and `my earlier`. A fenced code block and a block quotation hold evidence, so the check skips their lines, and it skips the text of an inline code span. The problem names the number of the line and the phrase, and one reply lists every refused line.

The labels on the issue hold the state. The job record holds the facts behind it. The job record is a hidden block at the end of the issue body, a JSON object ([ADR 0042](adr/0042-issues-labels-and-body-records-hold-roadmap-state.md)). A body can end in a code fence or an HTML block, such as a comment or `<pre>`, that it does not close. A write of the record then adds the close on a line of its own. When job blocks end the open block, the close goes before them (#6799). Thus the record stays hidden, and the next read finds it (#6729). A person can later open such a block above the record. The read then ends that block at the record line, and the next write closes the block before the record (#6785). Only a blank line ends an HTML block such as `<details>` or `<div>`. A person can remove that blank line above the record. The read then ends the block at the record line, and the next write puts the blank line back (#6791). The job record also holds the last value that a job set for each field (`Status`, `Owner`). Thus a job can tell its own label from a person's.

| State | Label | Set by | Record keys that hold the facts |
| :--- | :--- | :--- | :--- |
| New | `status/new` | Intake, or `devops roadmap return` | `refine.body_hash`, `refine.section_hash`, `refine.next_step` |
| Ready | `status/ready` | Refine, a clear of a stop, or the status sync | `stage.pr`, `stage.branch` (Staged) |
| Planned | `status/planned` | The status sync of the Service | The change folder on the default branch, or a merged `stage.pr` |
| In progress | `status/in-progress` | The Service, `devops repos worktrees add`, `devops pr create`, or the runner Job | `implement.job` with no `implement.job_state` |
| In review | `status/in-review` | The runner Job, or `devops pr ready` | `implement.pr` |
| Blocked | `status/blocked` | A stop of the runner Job or of the Service, or a manual label | `implement.stopped`, `implement.job_digest` (stopped). Setting it manually records nothing |
| Done | The issue is closed | The close of the issue | None |
| Owned by the Service | `owner/service` | Row `implement` | `implement.job` |
| Owned by an agent | `owner/agent` | `devops repos worktrees add`, or a claim | None |
| Owned by a person | `owner/human` | `devops roadmap claim` | None |

A closed issue holds no `status/*` and no `owner/*` label, because each round of the row `implement` of the Service removes them, with one request for each label (#4660). An `issues.closed` delivery makes the row due, and its interval removes a label that a writer added after the close. No file in the repository takes part. No label holds Done.

These are all the keys of the job record, by the job that writes them:

| Job | Keys | What they hold |
| :--- | :--- | :--- |
| Refine | `refine.body_hash`, `refine.section_hash`, `refine.failed_body_hash` | The hashes of the issue body and of the refine section, to see a change of text |
| Refine | `refine.needs_split`, `refine.next_step`, `refine.blocked_by`, `refine.block_paths` | Whether the Item needs a split, who acts next, and the open items and paths that block it |
| Refine | `refine.capped_after`, `refine.alternatives_asked` | The comment cap of refine, and the covering tool that refine asked a person about |
| Refine | `refine.deferred` | The numbers of the issues that refine filed for the deferred parts of the Item |
| Refine | `refine.judge` | The verdict of the review of a Ready proposal for an Item that a bot opened, `approved` or `refused`. The stage, implement and alternatives jobs take such an Item only when it is `approved` and its body hashes as `refine.body_hash` and `refine.section_hash` record |
| Refine | `refine.returned_body_hash` | The body hash of a round that looked again at an Item after the stage job returned it; a second return on that body waits on a person |
| Refine | `refine.tries`, `refine.failed_check`, `refine.failure` | The count of rounds whose job failed on the same body, the names of the failed checks, and the last error. A form check names each failed criterion with its index and part, such as `acceptance_criteria[0].then`, and its result line names the class `form_check` and each failed part. `refine.next_step` is then `retry`, and `failed` at 3 tries (`CONST_ROADMAP_REFINE_MAX_TRIES`). A refusal of the review of a bot Item is the check `judge_refused`. Only a decision marked `(a person decides)` makes refine wait on a person |
| Refine | `refine.judge_findings` | The open findings of the last refusal of the review, one on each line. The next round gives them to the model beside the whole failure of the earlier try, with no character cap, and a round that does not fail clears them |
| Refine | `refine.failed_at`, `refine.failed_step`, `refine.failed_class` | When the last model call of the Item failed, the step (`investigate`) and the failure class (a value of the taxonomy, such as `provider` or `parser`). The class comes from the type of the error. Refine leaves the Item out for the wait of its class (1 hour for `provider`, `plan_defect` and `ci_infra`, 6 hours for `parser`, none for `head_moved`), shows the step `retry`, and a round whose model call worked clears all three. A failure that the text caused ends its wait with a body edit. Intake keeps the failure of a candidate in its record file (`IntakeRecord.failed`), not in a job record |
| Refine | `refine.comments_seen`, `refine.commented_at`, `refine.wait_refs` | What the last read of the comments of a waiting item gave: the count of comments of the issue listing, the time of refine's last comment, and the issues and the paths of the tree of the round that the wait text names. A round reads the comments again only when the count moves, or when the record holds a path that the tree does not hold |
| Refine | `refine.read_at` | The time at which the last written non-failed round read the comments (#6371). The wait of the Item starts at this time so a reply made while the round ran reaches the model next, while earlier replies and refine's own comment end no wait. Falls back to refine's last comment when absent (replacing legacy `refine.repeated_at`) |
| Refine | `refine.frame` | The number of the Item whose comment holds the owner-question frame that the last round asked: the Item itself or the older Item that its link names. When the open Item that holds the frame of that question is another Item, the wait ends and the next round posts the frame |
| Refine | `refine.rules` | The version of the rules that set the next step of the last written proposal: the time from which they hold (`CONST_ROADMAP_REFINE_RULES_SINCE`). A wait on a person with an older version, or with no version and an older refine comment, gets one new round |
| Refine | `owner_question.hash`, `owner_question.text`, `owner_question.answer` | The hash and text of the open question for the owner, and the recorded answer from a trusted reply |
| Alternatives | `alternatives.checked_at`, `alternatives.body_hash`, `alternatives.verdict`, `alternatives.tool`, `alternatives.tool_id`, `alternatives.adr_hash`, `alternatives.refs`, `alternatives.brain_used`, `alternatives.failed_at`, `alternatives.failed_error`, `alternatives.failed_reason` | When the check ran, the text it read, its verdict, the tool it found and the canonical id of the tool, the hash of the ADRs that the model read, the links of the reference step, and the brain entries that its digest used; when the last check failed, the class of its error, and its reason code, until a check is written |
| Retitle | `retitle.skipped` | A hash of the title, the body and the `stage.pr` mark that the retitle job read when it left an Item with a long title or an unlisted title type (a person's edit, no plan title, no usable reply of the model, or a type with no correction). The job writes it once, with one log line that names the reason, and does not select the Item again while the hash holds. A change to the title, the body or `stage.pr` selects the Item again; a comment does not |
| Consolidate | `consolidate.declined` | The ids of the groups that a person declined for the Item as the anchor, joined by commas, written by `devops roadmap consolidate --decline <group-id> --confirm`. A group id follows its members, so a group whose members changed is a new group |
| Claim | `claim.replaced_status` | The Status that the Item held before an agent claimed it, restored when the claim is released |
| Stage | `stage.branch`, `stage.pr`, `stage.sha` | The staged branch, its draft pull request and its last commit |
| Stage | `stage.needs_split`, `stage.file_cap` | The group over the budget, and the cap of that measure. The task groups with their size are in the plan-state comment of the plan pull request, and in no key (#6197) |
| Stage | `stage.ready` | The plan pull request that the Service has seen leave the draft state |
| Stage | `stage.needs_fix` | The plan pull request that the Service told about the label `verdict/fix-plan` |
| Stage | `stage.jev` | The head commit that the Jev completeness check held a draft on, as `<sha>:held` or `<sha>:error`. A held head is not asked again; an error is asked again in the next round and its note is posted once. A new head commit is checked again. The check runs only when the setting `roadmap.stage.jev_completeness` is true |
| Stage | `stage.pending` | The intent mark of the stage job, as JSON with the branch name and the time. The job writes it before the push and clears it with the record after the draft. An open Item with the mark, a pushed branch and no `stage.pr` is an orphan: a round at least 1 hour later closes its draft, deletes its branch and clears the record, unless another author wrote to the branch. The pod of a stage Job that runs again judges the mark of its own Job at once. An orphan of a Ready item keeps its App-only branch on origin and keeps `stage.pending`, and resumes on it (#5499, #6668) |
| Stage | `stage.job` | The check-out of a stage Job (#5483): the name of the Job that plans the Item. The stage row of the Service writes it with the claim `owner/service` before it creates the Job (#4559), and the Job clears it and the claim when it checks in. The stage row checks in for a Job that ended with no check-in. A removal or a rejection of a plan keeps it |
| Stage | `stage.job_at` | The time of the check-out of a stage Job. The Job clears it when it checks in |
| Stage | `stage.job_deadline` | The time at which the deadline of the stage Job of the check-out ends. The Job clears it when it checks in |
| Stage | `stage.job_result` | The check-in of a stage Job, as JSON with the Job, its result (a result of a round, or `deadline`) and the time. The Job writes it at its end only when `stage.job` names the Job. For a Job that ended with no check-in, the stage row writes it with the result `evicted`, `deadline`, `failed` or `succeeded` (#4559) |
| Stage | `stage.evictions` | The evicted stage Jobs of the Item on one body, as JSON with the hash of the body and the count (#4559). The stage row frees the first 3 with no failure mark; a later one counts as a `ci_infra` failure |
| Stage | `stage.text_hash` | The hash of the text of the Item that the plan came from |
| Stage | `stage.rejected` | A plan that a person rejected, as JSON. It holds the pull request, the time of the close, the files that the reason names and that the tree of `origin/<default>` holds, and the text hash. The job leaves the Item out until the text or one of those files changes. A staged plan clears it |
| Stage | `stage.restage` | The one re-stage of a draft plan that failed the plan check, as JSON with the draft pull request and the hash of the text of the Item. The job replaces the plan on the branch of that draft and updates the draft. A plan that fails the check again on the same text holds the Item until a person edits its text. A staged plan clears it |
| Fix-plan | `fix_plan.key`, `fix_plan.attempts` | The plan pull request and the head of the last attempt of the step `fix-plan`, as `<pull>:<head>`, and the attempts on that head. The step reads the plan of the head first, and writes both before its first model call, so a deadline kill counts the attempt. An evicted attempt gets the count before it back, for 3 evicted attempts on a head (#5413). A plan that the plan reader refuses changes neither key. After a push, the key names the new head with 0 attempts. An Item with `roadmap.fix_plan.head_attempts` attempts on the head of its plan (default 2) is left out (#5061, #5440), except for one more attempt of a named run with `--skip-wait` when the attempts ran on an older release |
| Fix-plan | `fix_plan.revisions`, `fix_plan.at`, `fix_plan.result` | The revisions that the step pushed to the pull request of the key (at most `roadmap.fix_plan.revisions`, default 3), the time of the last attempt (the next waits 6 hours), and its result: `revised`, `cleared`, `regated`, `dismissed`, `unchanged`, `stopped`, `failed`, `unreadable`, `timeout` (the time budget of the step ended, #5363, or SIGTERM came after it) or `evicted` (an eviction, a node drain or a stop of the Service ended the attempt, #5413). A plan that the reader refuses writes only `fix_plan.at` and `fix_plan.result` `unreadable`, so the next read waits 6 hours and uses no attempt (#5213) |
| Fix-plan | `fix_plan.version`, `fix_plan.evicted` | The release of devops-cli that ran the last counted attempt, and the evicted attempts on the head of the key that did not count (at most 3, reset with the head). A free evicted attempt gets `fix_plan.at` and `fix_plan.version` of the attempt before it back (#5413) |
| Stage | `stage.failed_at`, `stage.failed_error`, `stage.failed_detail`, `stage.failed_step`, `stage.failed_class` | When the last plan or write of the Item failed, the type of its error, the reason of the failure (holding the finish reason and output token count when the output token limit cuts a reply), the step that failed (`plan` or `apply`) and the failure class (a value of the taxonomy, such as `provider` or `plan_defect`). The class comes from the type of the error. The job leaves the Item out for the wait of its class (1 hour for `provider`, `plan_defect` and `ci_infra`, 6 hours for `parser` and `plan_unreadable`, none for `head_moved`); a staged Item or an Item stopped on the budget clears all five |
| Stage | `stage.plan_defects`, `stage.plan_defects_body` | The count of the `plan_defect` and `plan_unreadable` failures of the Item on the same body, and the hash of that body without the block of the alternatives job. A body edit starts a new count, and a failure of another class keeps it. The failure that reaches `roadmap.stage.plan_defect_limit` (default 3) returns the Item to New with one comment that lists the problems of the last plan, and clears both keys; a staged Item clears both |
| Implement | `implement.sha`, `implement.branch`, `implement.pr` | The last commit, the branch and the pull request |
| Implement | `implement.repair_rounds` | The count of repair rounds that the agent of the run spent on failed hooks. The Service clears it in the write that records a new Job (#8176), and `prepare` clears it |
| Implement | `implement.plan_summary` | The summary of the plan for the title of the pull request. `prepare` writes it once from the plan commit, because a later push puts the plan inside a commit of the bot |
| Implement | `implement.stopped`, `implement.failure`, `implement.spend`, `implement.tools` | The step that stopped the Item, the class of its failure, the model requests and tokens, and the counts of the tool calls of the last run. The Service clears the counts of the tool calls in the write that records a new Job, so the report of a Job reads no counts of an earlier Job. The spend is the sum of all Jobs of the Item that reached `publish`: `publish` writes it once, at the end of a run, and a Job that ends before `publish` writes none. A retry by a person clears the spend |
| Implement | `implement.left_action` | The action left with the stop, as a value of `FailureAction`: `retry`, `repair`, `amend`, `return`, `raise_limit` or `wait`. The job writes it with the stop, and a retry and each clear rule of the Service remove it with the stop |
| Implement | `implement.spend_counted` | The tokens of `implement.spend` that the token counter already holds. The Service writes it when it reports a Job and adds only the tokens above it to the counter, so each Job counts once. A spend below it counts whole, and the count follows it. A retry clears it with the spend |
| Implement | `implement.check` | The check that failed in the stop |
| Implement | `implement.result` | How the run of the Job ended: `drafted`, `stopped`, `yielded` or `skipped` (the Job left the Item out). The Job writes it as the last mark of its end and clears it in its first record write. The Service clears it when it records a new Job. A Job with `drafted` or `yielded` caused no stop, so the Service sets no stop for the Status that it left. A Job with no result, such as a killed pod, gets its class from its log |
| Implement | `implement.skips` | The `skipped` Jobs of the Item in a row. The first 3 are no stop and no attempt (#8001) |
| Implement | `implement.checked_sha`, `implement.published_sha` | The commit that `publish` pushed. `prepare` clears `implement.published_sha`; the job clears both at the end of a drafted run |
| Implement | `implement.job`, `implement.job_state`, `implement.job_digest` | The runner Job that the Service made, its state after a round reported it, and the digest of the runner image that the Job ran |
| Implement | `implement.needs_fix` | The draft pull request that the Service logged as left out for the label `verdict/fix-plan`. A round that judges the Item and does not leave it out for the label clears it, so a new label is logged again |
| Implement | `implement.continuations` | The count of the Jobs that the Service made to continue a run that ended with no result. It holds a count and no other data, and it stays after a clear |
| Implement | `implement.digest_clears`, `implement.digest_clear_commented_at` | The clears of a stop by a new runner image (the class, the digest and the time of each), which stay after a clear, and the time of the last comment of such a clear |

## The issue of a record

A record is the record of the issue that a job wrote it for. An issue that a person transfers to another repository keeps its body, and its record then names the branches and the pull requests of the repository that it left. A job names each branch `<type>/<issue>-<slug>`, so a recorded branch tells the issue number that the record was written for. A read gives an empty record when a branch that the block names (`stage.branch`, `implement.branch`, the branch of `stage.pending`) names another issue number. The next record write of the issue replaces such a block, and each stage round replaces the blocks that it finds, so the item starts as a new item of its repository (#7347). The labels of the issue stay as the person moved them. The record of the issue reads as before, and a write gives the same block as before. A row also proves a recorded name before it writes for the item: a pull request is the plan of an item only when its head branch is `stage.branch`, and a recorded branch is the branch of an item only when it names the item.

## The stop and retry path

The log comment, the suspension of a row and the other details are in [docs/CLUSTER.md](CLUSTER.md#roadmap-service), Roadmap service step 16, and Runner Jobs.

1. A run ends with no commit or with a failed hook, a conflict arises, or a command fails. The runner Job pushes nothing and comments the stop on the issue.
2. The Job sets `status/blocked` and records the step in `implement.stopped` and the class of the failure in `implement.failure`. The Status function of the Service derives Blocked from that record, so the runner and the Service name the Status in one place.
3. A Job that ends with the Item still in progress, or Ready or Planned with no stop, is a stop that the runner could not write. The next round of row `implement` sets the Item to Blocked and records `implement.stopped` as `job`, and the class of the log in `implement.failure`. A Job with the result `skipped` is no such stop (#8001).
4. The Service records the digest of the runner image in `implement.job_digest` when it makes a Job. The report comment of the Job names that digest. This is the digest of the stop.
5. The Service makes no Job for a Blocked Item. Three rules take it out of Blocked, and a comment of the Service names the rule that ran:
   - **retry**: an account with write access comments `implement: retry` after the stop comment. An agent comments it only after the fix of the cause merges, at most 1 time for each stop. The next round clears the stop at once, whatever the digest.
   - **continue**: the stop is `job`, and the class of the stop in `implement.failure` has the action `retry` in `ACTION_BY_CLASS`. The Job ended with no result. Examples are a pod that the kernel killed or evicted, a stalled Job that the Service ended, and a Job that no longer exists. The count in `implement.continuations` is less than `roadmap.implement.continuations_per_item`. The Service makes a new Job at once. This rule runs before **digest**, reads no template and spends no clear by digest.
   - **digest**: the digest in the template of CronJob `devops-cli-runner` is not the digest in `implement.job_digest`, and the class of the stop in `implement.failure` has the action `retry` in `ACTION_BY_CLASS`. A new image may fix the cause of such a stop, so the Service clears it. A new image cannot fix a plan, a premise, a refused tool, a failed test or a lost test, so a stop of another class waits for the retry rule.
6. A clear removes `implement.stopped` and sets `status/ready`, or `status/planned` when the plan is on the default branch. The same round takes the Item again, with its branch and its draft pull request.

The commands `devops roadmap explain` and `devops roadmap inbox` print the state of a stop from the job record, and send no request for it. `devops roadmap explain` prints the step of `implement.stopped`, the class of `implement.failure` and the action left in `implement.left_action`. The line of a Blocked Item in `devops roadmap inbox` names the class and the action left. A stop whose record holds no class and no action left, as a stop of an earlier runner image, prints that the record holds none.

Each new Job overwrites `implement.job_digest`. So a second stop on the same image finds equal digests, and only a retry clears it. A stop with no digest on record, a stop with no class on record, and a template with no digest wait for a retry. The exception is a stop `job` with a class whose action is `retry`: a continuation needs no digest.

Each continuation adds 1 to `implement.continuations`. The count stays after a clear, and a retry does not reset it. The setting `roadmap.implement.continuations_per_item` (default 2) bounds it, and 0 turns the rule off. The comment of the Service says "continuation n of N", and at the limit it adds "No continuation is left". At the limit, a retry comment still clears the stop. A new runner image also clears it by the rule **digest**, within the limits of that rule.

The new Job takes the branch from `origin`. Only `publish` pushes, at the end of a run that ended well (#3702), so the work of a Job that stopped or ended before `publish` is lost. A branch that holds the archived change is taken too: its plan passed the check before the archive (#3645).

A class with another action waits for a retry. For example, `oom` has the action `raise_limit`, and a second run on the same limit ends the same way. The rebase of the agent phase settles the generated documents and `uv.lock` itself; another conflict stops with the class `conflict` and the action `wait`, until the model step of #6640. Only a sign in the log gives the class `oom`. The Service reads no pod status, so a kill with no text in the log is continued as `ci_infra` (follow-up #3727). A stop that the runner wrote, with a step in `implement.stopped`, is no continuation.

Each clear by digest adds an entry (the class, the new digest and the time) to `implement.digest_clears`, and the list stays after the clear. The setting `roadmap.implement.digest_clears_per_class` (default 1) bounds the entries of one class, and `roadmap.implement.digest_clears_per_item` (default 3) bounds the entries of the Item. A stop at a limit stays Blocked until a retry comment, also for `ci_infra`. The Service writes at most one comment for a clear by digest in 24 hours for an Item (`implement.digest_clear_commented_at`), and it records the clear either way. The rule reads no image content, because the Service holds digests and no map from a digest to commits. When the Service takes an Item, it sorts by priority, then an Item with no digest clear before an Item with one, then by number. So a retried Item does not keep new Items from running, and a retried Item of a higher priority still goes before a new Item of a lower priority. The Service takes no Item that an agent or a person claimed, and it never clears a `status/blocked` label that a person set. The ledger of failed rounds is a different thing: it suspends a row after three failed rounds on the same input, and the stop path does not change it.

## The failure classes

A stop has a class (`roadmap/failure.py`, #3065). A stop site that knows its cause passes the class itself (#3476): the classes `no_change_in_fix` and `limit_reached` come from the agent run, `tests_lost`, `output_cap`, `outside_plan` and `git_config` come only from a record of an earlier Job (#8040), the step `fix-plan` gives `timeout` to an attempt that spent its time budget (#5363), the refine round gives `form_check` to a proposal that fails a form check (#6327), and no rule makes them. For any other stop, the classifier is a pure function of the error text, the exit status, the refusal of a tool, the name of the check and the log of the check. It never reads the last message of the agent, which is a claim that no check verified. A failure that no rule matches is `ci_infra`. The stop comment starts with the failed check and the end of its log, then names the class, the action taken and the action left. It shows the last message of the agent as a claim that no check verified. The Job log holds one line with the class and the action left. The Service adds 1 to `devops_cli_service_implement_failures_total` with the labels `class` and `repo` when a round reports the Job. A Job that left the Item with no result gets the class of the tail of its log. A stop whose text names a failed thread or process start of a local command, such as `unable to create threaded lstat`, `fork failed` or `can't start new thread`, takes `ci_infra` and not `provider`, whatever the words `temporarily unavailable` of its text (#8036).

| Class | Default action | Meaning |
| :--- | :--- | :--- |
| `provider` | `retry` | The model provider answered with an error or did not answer |
| `parser` | `wait` | The provider could not parse a call of the model, or the output did not validate |
| `test` | `repair` | A test failed |
| `lint` | `repair` | A lint, format, hook or static check failed |
| `types` | `repair` | `mypy` or another type check failed |
| `plan_defect` | `amend` | The plan cannot be run as written: an archived change holds an unticked task, the strict validation of the specs refused a spec after the archive moved the change folder (#4503), or the model review of the stage found an open finding. A plan with an open finding stays in draft with `verdict/fix-plan` and counts as no staged plan |
| `premise_false` | `return` | The premise of the Item is false. The step `fix-plan` gives it to an attempt that a false premise stops (`stopped`), and leaves the return to an agent, which runs `devops roadmap return` after a second agent checks the evidence |
| `oom` | `raise_limit` | A process was killed for memory |
| `timeout` | `retry` | A command or a model call ran out of time, or the step `fix-plan` spent its time budget (`roadmap.fix_plan.time_budget_seconds`) |
| `refused_tool` | `wait` | A tool refused the calls of the agent, or came back as a retry too often, or the process runner refused a command of the job before it started (`SecurityError`) |
| `refused_reply` | `wait` | A pull request title or body broke a form rule two times, or held a placeholder |
| `conflict` | `repair` | A rebase or the pull request has a merge conflict |
| `ci_infra` | `retry` | The infrastructure failed, and every failure that no other class matches |
| `no_change_in_fix` | `wait` | A run of the agent made no commit. The stop shows the last message of the agent. An agent reads it and chooses the action, and a second agent checks the choice |
| `tests_lost` | `wait` | A record of an earlier Job: the agent removed or renamed a test |
| `head_moved` | `retry` | The item changed while the job worked. The next round reads it again |
| `output_cap` | `raise_limit` | A record of an earlier Job: a model reply reached the output cap |
| `limit_reached` | `raise_limit` | A run of the agent reached a usage limit of `roadmap.implement` (`max_requests` or `max_tool_calls`), or the kubelet evicted the runner pod for a storage limit (#5960). The reason names the limit |
| `read_only_path` | `wait` | A command wrote to a path that the Job mounts read-only. A new attempt or a new runner image writes to the same path, so an agent fixes the cause in a pull request |
| `outside_plan` | `wait` | A record of an earlier Job: a change outside the paths of the plan |
| `git_config` | `wait` | A record of an earlier Job (#3702) |
| `plan_unreadable` | `wait` | The plan reader cannot read back the rendered files of a plan, or reads facts that differ from the proposal (#5214) |
| `spend_limit` | `wait` | A model call got HTTP 401 or 403, and the provider said that its key reached its spend limit (#6821), or it got HTTP 402, which says that the key has too few credits (#7261). The error names the spend limit and the person step: raise the spend limit of the key at the provider, or change the key. A Job that stops for it leaves the class in the error line of its log, which the Service reads. Only the error of the project gives the class, and not the raw text of the provider, which a test or a plan can hold |
| `form_check` | `retry` | A refine round wrote a proposal with an empty part that the schema allows: no problem statement, no existing-tool answer, or, for a proposal that fits one pull request, no criterion or a criterion with an empty part. A field that the schema refuses is `parser`. The result line names the failed parts (#6327) |

The Job takes one action by itself: the repair rounds of `roadmap.implement.repair_rounds` after a failed hook.

The action left is the default of the class, or `wait` when the Job took that default already. An agent runs the other actions: `implement: retry`, a fix in a pull request for `repair` and `amend`, `devops roadmap return`, and a pull request of the limit for `raise_limit`. A second agent checks the evidence of the stop first, and the agent takes at most 1 action for each stop ([Agent Steps](../SECURITY.md#agent-steps)). A spend limit at the provider stays with a person, who logs in there. The issues #3060, #3062 and #3098 own their dispatch.

## The three gates

Only a person passes a gate. No agent and no Service job merges a pull request.

| Gate | Decision | What happens after it |
| :--- | :--- | :--- |
| G1 | A person merges the plan pull request | The change folder is on the default branch. The Service sets `status/planned` |
| G2 | A person merges the implementation pull request | The squash commit closes the issue. The row `implement` of the Service removes the labels |
| G3 | The workflow `release-merge.yml` merges the release pull request every 6 hours, or a person merges it | release-please makes the release. The images roll ([RELEASE_CYCLE.md](../RELEASE_CYCLE.md)) |

A pull request of the Service waits at G2 for an independent review with evidence: the tests that ran, the fail-to-pass result of a fix, and the scope against the plan. A person merges it only when that review shows that it is safe. The Service continues to run during this time.

## Inbox

The command `devops roadmap inbox` lists what waits for a person: the pull requests at the three gates, the blocked items, the items that wait in refine, the stage retries, the drafts, the old claims and the state of the labels. [The inbox page](roadmap/inbox.md) tells each class and the reads of a run.

The counts of the lines are the gauge `devops_cli_roadmap_inbox_items`, with the repository as `repo` and the kind as `kind`. The metrics row of the Service sends the gauge at each round, and the command sends it when it runs. The panel `Inbox Items by Kind` of the project dashboard shows the count of each kind of each repository. The alert `RoadmapPersonCauseInflowHigh` (`k8s/devops/alerts/inbox.yaml`) fires when the typed person causes add more than 24 items in a day.

A person reads the panel, and not the issue. So the gauge proves itself with live values: a comment on #2968 records the values of the gauge of 7 days after the merge, as [the live proof](guidelines/agentic-jobs.md#other-measures) of the guideline asks.

## The manual path

An agent or a person can run the work of the Service for one Item. The Item must be Staged or Planned, and nobody may hold its claim. A Blocked Item is not startable: comment `implement: retry`, and the next round of row `implement` clears the stop. The command `devops k8s run-job --template runner <args>` makes the Job. Its options, and the rule for `--repo`, are in [docs/CLUSTER.md](CLUSTER.md#runner-jobs), Runner Jobs. The same stop and retry path applies.

## The diagram

```mermaid
stateDiagram-v2
    [*] --> new: 1 Capture
    new --> ready: 2 Refine
    ready --> ready: 3 Plan pull request open
    ready --> planned: G1 plan merged
    ready --> in_progress: 4 Claim, 5 Implement
    planned --> in_progress: 4 Claim, 5 Implement
    in_progress --> in_review: 6 Verify, pull request ready
    in_progress --> blocked: stop
    blocked --> ready: implement retry, a continuation of a Job with no result, or a new runner image for a retry class within the limits
    in_review --> closed: G2 merge, 7 Review and merge
    closed --> released: G3 release pull request, 8 Release and learn
    released --> [*]
    new: status/new
    ready: status/ready
    planned: status/planned
    blocked: status/blocked
    in_progress: status/in-progress
    in_review: status/in-review
    closed: closed, no status label
```

## The runner image

The runner image builds FROM the devtools image (`ghcr.io/dan-petty/devtools`, #4361), which gives the tools that the gate and the hooks need, listed in `RUNNER_TOOLS` in `src/devops_cli/roadmap/runner_tools.py`. It holds `actionlint`, `shellcheck`, Trivy, npm and osv-scanner, so a hook of a repository can run them. The image scan of the runner reports its findings to code scanning and stops no build, because the tool binaries of the devtools image hold fixed findings at their newest release. SECURITY.md records this exception (Dedicated Development Resources and Sandboxes).

A verification command of a plan starts with a program of `VERIFICATION_FIRST_WORDS` (`src/devops_cli/roadmap/verification_command.py`) or with the `!` of a negative search (`! git grep`). The stage gate and the plan reader read the same rule (`read_verification`).

## The open plans in the stage context

Before the planner writes a change, the stage job reads the open pull requests of the repository and the files that each one changes, in one GraphQL request for each 100 open pull requests. It lists each pull request whose files meet a path that the item body cites, with its number, title, state, plan mark and shared paths. For each metric name that the item body cites and that `INSTRUMENTS` holds, it lists the other files that hold the name at the staged commit. The stage prompt tells the planner to write each entry into `dependencies`, and the gate refuses a plan whose `dependencies` field is empty when the context lists an overlap. The comment of the staged item states the number of GraphQL requests.

## Measure the stage job

The stage job has a golden set: the plans of 2026-11-01 and later plans, each with the defects a review found in it, and the good plans, which have none. It lives in `tests/fixtures/roadmap_eval/stage/`, one folder for each plan. A change of the stage prompt or of the checks needs a measure, and this set gives it.

Run the live eval on demand. It calls a model through the gateway and is no part of `devops ci`:

```text
uv run devops roadmap eval stage --model <model>
uv run devops roadmap eval stage --model <model> --no-toolbox
uv run devops roadmap eval stage --toolset extended
uv run devops roadmap eval stage compare base extended
uv run devops roadmap eval stage compare base extended --runs 3 --verify
uv run devops roadmap eval stage compare base extended --dry-run
uv run devops roadmap eval stage --case 2260 --dry-run
uv run devops roadmap eval stage --replay
```

- **The live run** plans each case with the real stage planner and a checkout of the commit the plan was staged on. The planner has the read-only toolbox of the job (#3037): it reads the files of that commit, searches them, reads the git log and the base specs, and then gives its plan. The facts context of the request takes the failure classes, the runner tools and `NOT_IN_RUNNER` from the installed modules, because the runner image is the devops-cli image for every repository (#4628). It takes the Dockerfile packages and the pod security settings only from a commit that holds `runner_tools.py`. The run reads each of those files at the case commit and then in the checkout of the run, because the cases are frozen at commits that can lack them (#4207). The job reads the staged commit only, and it leaves out an image fact that the commit does not hold. It prints one row for each type of defect, a score, and each case with its outcome and masked reason (`gateway_429`, `timeout`, `provider`, or `schema_refusal` when failed). It stores the same report as JSON under the data directory, in `roadmap_eval/stage/`. `--no-toolbox` plans with one call and no tool, as the job did before the toolbox. Both modes print the same table and store a report of the same shape. A case whose `base_commit` is `NO_COMMIT` (forty zeros) holds no commit, because the change of its plan was never merged as that plan. The live run leaves it out and names it in the report (`left_out`), and it does not change the exit code. A commit that git cannot check out ends only its own case as `failed`, and the report of the other cases is stored.
- **How to read the score.** The planner sends a refused reply back, so the plan it ends with always passes the gates. The score therefore judges the first reply of the model. For a type of defect that a gate catches, `Cases` counts the plans that had it, `Avoided` counts the first replies that passed the gate, `Caught` counts the first replies that the gate refused, and `Rate` is `Avoided` over `Cases`. A type that no gate judges yet shows its count and a dash, because only a reviewer can judge it. `Score` is the share of avoided defects over all scored rows. A first reply that breaks the schema is sent back inside the client, so the run cannot see it. The `kind` row therefore shows its count and a dash too, and the replay measures that gate. A case whose model breaks the schema twice ends `failed`, and it counts as neither avoided nor caught.
- **The replay** calls no model and reads no git. It runs the recorded plans through the gates and lists, for each gate, the known defects it catches. The `paths` gate is `check_proposal`, the check that the job runs on a reply: the path rule, the rule that a manifest plan names the tests of the manifest (#3972), the rule that a behavior group names an existing test of each module that it changes (#3414), the rules of the spec delta (#3013) with the capabilities of the case, the rule that refuses a read of a missing field of a named Pydantic model and names the module (#3344), and the form of the `verify` commands and of the new test files (#3015). It is one gate, as the job runs it, so it judges the defects of the types `missing_path`, `spec_delta_wrong` and `verify_form`; a defect that it refuses for another reason than a missing path holds the text of the problem as its `message`. The `criteria` gate (#3019) checks that the `criteria` list of the reply maps each acceptance criterion of the issue to a group or to `pending-person`. An acceptance criterion is a top-level item of the list under the heading `Acceptance criteria` in the text that a person wrote, before the refine block; an issue with no such list has none. The check reads the whole issue body, and a refused reply names the exact text to copy. A recorded plan has no `criteria` list, so the replay does not judge it, and its dropped-criterion defects have the gate `none`; the run of the model judges the gate on the first reply. It exits 1 when a gate stops refusing a known-bad plan, or refuses a good plan. The test suite runs it on the whole set. A defect for a gate that does not exist yet is marked `pending`: the replay lists it and fails nothing. No defect has this mark now. When a gate lands, its pull request sets the gate in the case files, and the replay checks it from then on. A recorded plan cannot show some defects of a type that a gate catches: the facts of a case hold a thinned tree and no text of the base specs, and the replay reads no code and no git. Such a defect has the gate `none` and a `reason` in `case.json`. This holds for the code that a plan ignores (`ignores_existing_code`: #3012 gives that code to the model as input and checks nothing on the reply) and for the order of the work (`task_order`: #3017 refuses only a path that a later group creates). The report prints, for each type of defect, the defects that a gate caught and missed, and the defects that no gate judges, and then the share of all the known defects that a gate judges. A change of a gate states these counts before and after.
- **The comparison of the toolsets.** `devops roadmap eval stage compare <toolset> <toolset> ...` plans the same cases with each named toolset and prints one table. A row gives the gate defects, the verification defects, the tool calls, the requests, the input tokens, the output tokens, the elapsed time and the cost, so an agent chooses a toolset from the measured defects, then the cost, then the time, and a second agent checks the choice against the table (#3239). The command runs each case three times by default (`--runs`), because the reply of a model differs between runs, and one line for each case states its number of runs and the minimum and the maximum of each measured value. It prints one delta line for each toolset after the first, as `<toolset> - <first toolset>`, and the table keeps the raw values. The cost of a row comes from the AI spend pricing registry, and a model that the registry holds no price for shows `unpriced`. The verification column shows `not run` unless `--verify` asks for the verification pass. The comparison reads the golden cases and the staged-item replay cases of `tests/fixtures/roadmap_eval/staged/`, in the same case format, and `--staged-cases` names another folder. `--dry-run` makes no model call and states the cases, the runs, the toolsets and an estimated cost. A live comparison calls a model through the gateway, so a person approves it. The MCP server publishes no tool for `roadmap eval stage`, because the command is no row of `CONST_MCP_EXPOSURE_TABLE`.
- **The comparison of two planner inputs.** `devops roadmap eval stage --arm B` adds the text of [docs/roadmap/stage-guide.md](roadmap/stage-guide.md) to the instructions of each plan call, and `--arm A`, the default, plans from the input of the job (#5501). `--guide <path>` reads another guide file. Each result row of the stored report names its arm, the problems of each gate in its first reply and the problems of the plan check rules in its first reply. `devops roadmap eval stage arms <report> ...` pairs the cases of the two arms, counts a case as a pass when its first reply has no gate problem and no plan check problem, and prints the exact two-sided McNemar p and the lift of arm B in points. The rules of the title and the body of the pull request are not part of the measure. The option applies to the live run only.
- **The rule for a new gate.** A plan or a pull request that adds a gate to the stage job gives two results before it merges. The first is the refusals of the gate over the merged plans: run `uv run devops roadmap plan-recheck --source . --branch HEAD` in the checkout of the branch, copy the lines under the name of the gate (a member of `ProposalGate`), and mark each one as a hit or as a false refusal. A refusal on a merged plan is a case to review, not a proven false refusal. The second is a replay of the defect that the gate cites, with `uv run devops roadmap eval stage --replay`. The pull request states both in a comment. `plan-recheck` gives the gates no premise probe, no open pull request, no recorded search and no plan of another open item, and it measures no group, so a gate that needs one of these shows no hit in it ([the plan-recheck page](roadmap/plan-recheck.md) lists the rest).
- **The rule.** A pull request that changes the stage prompt (`roadmap_stage_change.md`) or a check of the stage job (`check_proposal` and the gates it calls) states the score of the same model before and after the change. Use one model for both runs, and say which. To measure the toolbox, run the same model with and without `--no-toolbox` on the whole set, and state both scores. The stage job refuses a plan that changes `src/devops_cli/ai/tasks/roadmap_stage_change.md` unless one group task holds `uv run devops roadmap eval stage --limit <n>` with the words `score`, `before` and `after`, because the replay calls no model and cannot move the score of a prompt change. It refuses a plan that changes `src/devops_cli/roadmap/stage/stage_change.py`, `src/devops_cli/roadmap/stage/stage_form.py`, `src/devops_cli/roadmap/stage/stage_paths.py`, `src/devops_cli/roadmap/stage/stage_criteria.py`, `src/devops_cli/roadmap/stage/stage_meta_text.py` or `src/devops_cli/roadmap/stage/stage_eval_gates.py` unless one group task holds `uv run devops roadmap eval stage --replay` with those words, and a plan that changes both paths needs both commands. `check_proposal` in `src/devops_cli/roadmap/stage/stage_change.py` holds the rule.

### What an acceptable stage score is

A plan is acceptable when a person merges it without rework. The golden set measures this before a plan reaches a person. A model, a prompt or a cap is acceptable for the stage job when the golden set shows all of these:

- **Recall.** After the gates and the verification pass, the job finds at least 90% of the known defects of the severities `blocker` and `major`. `devops roadmap eval verify` prints this recall and the floor, which is `CONST_ROADMAP_VERIFY_RECALL_FLOOR` (0.9), and states whether the recall reaches it. The verification pass returns a plan `roadmap.stage.verify_repair_rounds` repair rounds (default 2, #3039), and one more round while the last review fixes more earlier findings than it adds, up to `roadmap.stage.verify_repair_rounds_ceiling` rounds (default 4, #5066, #5409, #5440).
- **Good plans.** The verification pass makes no finding on the good plans of the golden set. `devops roadmap eval verify` prints the mean of the findings that would return a good plan to the planner, for each good plan that it verified, and the ceiling, which is `CONST_ROADMAP_VERIFY_GOOD_RETURNING_CEILING`, and states whether the mean passes it (#5411). Only a blocker or a major finding returns a plan, so a minor or a nit finding does not count. A pass that finds more defects must not get there by returning good plans.
- **Live plans.** At least 80% of the plan pull requests that the job opens in 28 days are merged without a hold. Measure the merged pull requests and record the share.

A cheaper model or a lower cap must keep the score of the baseline on the same eval. The score of the current model is no bar, because that model fails the live plans that a person reviewed on 2026-11-02.

### The model of the stage planner

The setting `ai.tasks.stage.model` sets the model of the stage planner, of the call that splits the groups, and of `devops roadmap eval stage`. The variable is `DEVOPS_CLI_AI_TASK_STAGE_MODEL`. A field of `ai.tasks.stage` that is not set takes the value of `ai`, and of no other task.

Each model role of a roadmap job has a task of its own in `ai.tasks`, so a model trial moves exactly one job (#5903):

| Task | Job and role |
| :--- | :--- |
| `intake` | The proposal of intake, `devops roadmap eval intake` and `devops roadmap eval jev` |
| `retitle` | The row `retitle` |
| `refine`, `refine_review` | The proposal and the investigation of refine, and the review of a proposal for an item of a bot |
| `alternatives` | The alternatives check |
| `consolidate` | The judge of `devops roadmap consolidate` |
| `stage`, `stage_review` | The stage planner and its verification pass, `devops roadmap eval stage` and `eval verify` |
| `fix_plan`, `fix_plan_review` | The planner and the verification pass of `devops roadmap step fix-plan` |
| `implement`, `implement_split` | The steps of the implement job, and the call that splits a task group |

A new step job adds a task of its own. A new job starts on `openrouter/deepseek/deepseek-v4.1-flash-1017`, and an agent tries it on `local/qwen3.8:27b` only after its grade reaches 80%. No roadmap job reads the tasks `analysis`, `verification` and `triage`. Each job task has the variables `DEVOPS_CLI_AI_TASK_<TASK>_PROVIDER`, `_MODEL`, `_REASONING_EFFORT`, `_OLLAMA_URLS`, `_CONTEXT_WINDOW` and `_MAX_TOKENS`, so a trial of a model with a larger window needs no change of the config file. An agent changes these settings in the deployed config only with a pull request of `k8s/devops/configmap.yaml` that cites the eval of [Find the cheapest model that is acceptable](#find-the-cheapest-model-that-is-acceptable), and a person merges it.

### Find the cheapest model that is acceptable

Measure first. Park each cost change, such as a budget (#3066), the model ladder (#3060) and a lower cap, until the baseline passes: a cap set before the baseline hides the cause of a failure.

1. **The baseline.** Run the eval with a hosted model that is likely to pass and that no hold of the owner covers ([SECURITY.md](../SECURITY.md), Hosted Models). Run it with the toolbox and without it, and run the verification eval with the same model. Each report holds the tokens and the spend in USD of its run, and the file is under `roadmap_eval/stage/` or `roadmap_eval/verify/` in the data directory.

   ```text
   uv run devops roadmap eval stage --model <baseline-model>
   uv run devops roadmap eval stage --model <baseline-model> --no-toolbox
   uv run devops roadmap eval verify --model <baseline-model> --source <repository>
   ```

2. **The gap.** Run the same commands with the current model. The difference of the two scores is the gap, as a number.
3. **The cheaper models.** Only when the baseline passes, try a cheaper model or a lower cap, one change at a time, with the same eval. Keep a change only when the score holds. Record the score and the spend in the pull request.
4. **The live setting.** An agent opens the pull request that sets `ai.tasks.stage.model` in `k8s/devops/configmap.yaml` to the cheapest model that passes. A second agent checks the reports against each bar above, and a person merges the pull request.

A run makes at least one model call for each case of the set. With the toolbox it makes more, because each tool call is one more request that holds the whole earlier text. Read the spend of a first run from its report before a second run.

### Measure the verification pass

After the gates, the stage job asks a model of the task `ai.tasks.stage_review` to review the plan with the issue, the start of each file that the plan cites (#3153) and the read tools of the planner (#3039). The same golden set measures it:

```text
uv run devops roadmap eval verify --model <model> --source <repository>
uv run devops roadmap eval verify --model <model> --source <repository> --resume <report>
uv run devops roadmap eval verify --case 2260 --dry-run
```

- **The cost.** An agent run reads until it has its findings, so the cost of a run depends on the model. On 2026-11-05 one case with the local verification model used 27 model requests, 18 tool calls and 578,119 input tokens in about 6 minutes, so a run of the whole set costs that amount times the number of cases. `--dry-run` lists the runs and not the tokens.
- **The run** reads the files that each recorded plan cites from the commit it was staged on, so `--source` must be a repository that holds those commits. It runs the pass of each case as an agent with the read tools of the planner, on the checkout of the case (#3039). It leaves out a case that holds no commit and names it in the report (`left_out`). It matches each finding to one labeled defect of the same type, the most serious defect first, and prints the recall of all labeled defects, the recall of the blocker and major ones with the floor, the recall for each type, and the findings on the good plans with the ceiling of those that return a good plan. The match does not read the severity of a finding. It stores the report, with the findings of each case, as JSON under the data directory, in `roadmap_eval/verify/`.
- **A stopped run.** The run creates its own report file when it starts: a unique part follows the time stamp in the name, so two runs that start in the same second get two files (#4488). The run writes the file again when each case ends, so a stop keeps the cases that ended. `--resume <report>` runs only the cases that the report lacks or that failed in it, keeps the other cases, and updates the same file (#4344). The model of the run must be the model of the report. A report from before #5410 names the place of each finding as text, and a report from before #5411 gives no finding a severity, so `devops roadmap eval verify --resume` and `devops roadmap eval screen --reviewer` refuse it: the command exits 1 and names the file. Run the eval again to get a report in the new form. To split the set between processes, give each process its own `--case` options, and resume each process from its own file.
- **How to read the score.** The match is by type and not by text, so a finding of the right type on the wrong spot counts. Read the findings in the report before you trust a high recall. A finding on a good plan is a false alarm. The score also counts those that would send the plan back to the planner.
- **The rule.** A pull request that changes the verification prompt (`roadmap_stage_verify.md` or `roadmap_stage_verify_tools.md`) or the model of the task states the score of the model before and after the change. The golden set scores the first review of a plan only. The prompt of a later review (`roadmap_stage_verify_later.md`, #5409) does not change that score, so a pull request that changes it replays the review rounds of real plans and states the open counts of each round before and after the change.

## Checks of the implement job

The runner Job makes two checks on the work of its agent: the hooks of the repository in the Job, and then the checks of the pull request. [The implement page](roadmap/implement.md#the-agent-run) gives the run.

- **Setup.** The runner image holds no dev dependency (#6517). The agent reads the documents of the repository and runs the setup commands that they name (#8040). The shell of the agent and the hooks get `node_modules/.bin` and the venv of the checkout first on PATH. A child that gets a token does not get this PATH, because the agent can write these folders.
- **Hooks.** The agent phase runs `pre-commit install --install-hooks` in a process that holds no token. Each run of the hooks reads the configuration of the default branch (`--config`), not the file of the checkout, so an edit of the agent skips no hook. After the agent, the Job runs the `pre-commit` and `pre-push` stages from the base to `HEAD`.
- **Repair rounds.** The setting `roadmap.implement.repair_rounds` (default 3) bounds the turns that a failed hook gives the agent. A run that used them all stops with the failed check, and the stop shows the end of its output.
- **Limits.** `roadmap.implement.max_requests` and `max_tool_calls` bound the run of the agent, and the deadline of the Job bounds its time.
- **Phases.** The Job runs `prepare`, `agent` and `publish` (#3702, [ADR 0030](adr/0030-roadmap-steps-run-their-agent-apart-from-the-app-key.md)). No run pushes before `publish`. The agent phase rebases onto the tip of `main` that `prepare` recorded: it takes the generated documents and `uv.lock` of `main`, runs `uv lock`, and tells the agent the files that it took. Another conflict aborts the rebase and stops the Item with the class `conflict` and the conflicting files (#5615); the model step for it is #6640. `publish` pushes one commit of the bot with a lease on the old tip of the branch, so a push of a person stays. The stage job applies the plan as one commit on the tip of `origin/main` and pushes it from a new repository, with `publish` (#6704).
- **After the push.** The Job sets the title and the body of the draft, comments the run on it, records `implement.result` as `drafted`, sets Status In Review and ends (#6559). It watches no check and marks nothing ready. The checks of the pull request stay the gate. Before the end, the Job asks `draft_readiness` with no check runs: a missing change, a task that is not ticked or a change that is not archived stops the item. In mode `on` of `roadmap.fix_checks.mode`, the watch row runs the ready path of the step `fix-checks` on a green draft and starts a fix-checks Job for a failed check whose name gives the class `test`, `lint` or `types`; modes `off` and `plan` leave a green draft a draft. A failed or cancelled check, or a conflict, has a repair owner only when the mode is `on` (`roadmap.fix_checks.mode` or `roadmap.fix_conflict.mode`), the class is one of these (or `conflict`), and the fix unit of the head has not ended with no repair (#5027, #5028). In each other case the watch row stops the item: Status Blocked, `implement.stopped` at `pull request`, the class, `implement.result` stopped, and one stop comment that names the check or the conflict. The row judges the latest run of each check name. It leaves a draft when an owner label of an agent or a person claims the draft or its item: such a draft gets no stop, no ready mark, no fix-checks Job and no fix-conflict Job, because the two fix steps refuse a claimed item. A stopped item gets no ready mark and no fix-checks Job until `implement: retry` clears the stop. A Staged item that delivers on its plan pull request gets the same rules.

- **Target repositories.** A repository that keeps files in Git LFS cannot use the implement Job: `publish` pushes from a new repository with no hooks, so no LFS object goes to the server, and the runner image sets up no `git-lfs`.
- **gh and git calls.** The Job, and each `devops` command, gives each gh and git child the token of the session as `GH_TOKEN` ([SECURITY.md](../SECURITY.md), item 15). In the runner Job only `prepare` and `publish` hold a token: the agent phase holds none (#3700).

A change that removes, renames or tightens a setting that `k8s/devops/configmap.yaml` or `devops-cli-config-overrides` names says in its OpenSpec proposal and in a comment on its pull request how the ConfigMaps change first ([Go-live check](CLUSTER.md#go-live-check)).

## Agentic jobs in devops-cli

The roadmap jobs apply the [agentic jobs guideline](guidelines/agentic-jobs.md) with no change. [The guideline index](guidelines/index.md) lists each shared guideline. This section holds the decisions of devops-cli: the targets that devops-cli adds, the document or the code that applies each rule, and the gap tracker. A program gives each measured value, and no document copies one:

- `devops roadmap eval grades` gives the grade, `p`, the interval, the top failure classes and the efficiency of each job ([job success](roadmap/job-success.md)).
- The dashboard `devops-cli Telemetry` shows the row `Roadmap Job Success` and the AI spend, request and tool call counters.
- [docs/CONFIGURATION.md](CONFIGURATION.md) gives the default of each setting of the jobs.
- `devops roadmap review run` gives the git facts of a review window, then `functional.change` when no OpenSpec fact is `ok`, then the facts of the catalog `src/devops_cli/roadmap/project_review/catalog.yaml` (#4692, #4730): the activity, OpenSpec, Service, alert, Kubernetes, agentic job, dependency and spend facts, each read at the end of the window and marked `expired`, `skipped` or `error` when it has no value. A repository sets its tag glob under `[review] tag_pattern` in `.devops/roadmap.toml` (default `v*`), and a version window fails before any commit read when no tag matches `tag_pattern`. Without an `ok` OpenSpec fact, `functional.change` takes bullet items under `### Features` and `### Bug Fixes` of the first release in `CHANGELOG.md`, then `feat` and `fix` commit subjects, then merged pull request titles from `listing.merged_titles`. When hot files exist and lizard reads none of them, `lizard.complexity` is `skipped` with its reason and `git.hotspots` keeps the churn rank. With `--dry-run` and no window option, `devops roadmap review run` lists each repository of `service.repos`, its catalog sections and fact IDs, unset `setting:` reasons, and condition text without starting programs or sending requests. A `rows` fact that groups or joins by namespace or pod reads only the namespaces of the setting `roadmap.project_review.namespaces` (#6615). A `rows` fact gives `error` when a row holds a namespace label outside them, or holds no namespace label and carries any label (other than `__name__`) not in the safe-label allowlist `_SAFE_ROW_LABELS` of [dispatch.py](../src/devops_cli/roadmap/project_review/dispatch.py) (#6632). The dispatcher refuses unlisted non-namespaced labels by default, so add any new safe grouping label to `_SAFE_ROW_LABELS` when adding a non-namespaced `rows` fact. The `base` metric of a fact, which tells whether an empty answer is none, is a metric of its query, unless the fact says in `base_reason` why it is another metric. Its probe reads the window when the query holds `{range}`, else only the end of the window, as the query does. A fact can give `not_before`, the first time of its series, and a window that starts before that time skips the fact. A `path:` condition reads the base and the head commits of the window with `git ls-tree`, not the working tree (#6612). `prometheus.stage_sli` is the share of the stage items of the repository that ended `staged` or `needs_split`, over the items that ended with a result other than `skipped` (owner decision of 2026-11-21 on #4692). #5219 adds the facts of the jobs: the configuration in force and the grades. The review keeps its own listing snapshot under `review-listing` in the roadmap state directory, and reads the issues and pull requests changed at or after the later of its watermark and the window start (#6603). It reads from the window start when the window starts before the first window that its snapshot covers. When that read starts after the watermark, the kept snapshot covers only the time from the read start. The review counts the Actions runs created after the start second of the window up to its end. For each created slice it reads the total first, and splits a slice whose total reaches the GitHub cap of 2,500 in two halves. For a slice under the cap it reads one count for each of the statuses success, failure, cancelled and in progress. A page with no total, a one-second slice at the cap, or status counts above a total give an error.
- `devops roadmap eval <set> --dry-run` lists the cases of an eval set. The fixture folders are under `tests/fixtures/roadmap_eval/`.

The open gaps of the agentic jobs are sub-issues of tracker #5543, or reference lines in it. This page holds no gap row.

### The targets that devops-cli adds

- **Stage.** The golden set and the live plans: [What an acceptable stage score is](#what-an-acceptable-stage-score-is).
- **Outer bounds.** The SLOs of the Service and of the LLM gateway (#4709). The admission policy of the runner Jobs sets the ceiling of a Job deadline ([Runner Jobs](CLUSTER.md#runner-jobs)), and the settings model refuses a limit above its bound.

### Where devops-cli applies each rule

A rule with no row applies as the guideline says.

| Rule or part of the guideline | devops-cli applies it in |
| :--- | :--- |
| P1, AW-L1, AW-L2 | [ADR 0020](adr/0020-a-decision-point-is-a-unit-of-a-workflow-with-a-resolver-chain-and-a-rule-goes-before-a-decision-model.md#2-the-resolver-chain) (the resolver chain; section 5 gives the modes of a decision point) and [ADR 0019](adr/0019-a-decision-step-asks-jev-short-closed-questions-about-evidence-that-tools-extract.md) (the decision steps). The skill [`ask-jev`](../.agents/skills/ask-jev/SKILL.md) gives the model kind for an agent. |
| P2 | [ADR 0005](adr/0005-review-findings-come-from-tools-not-models.md) |
| P3, AW-J1 | The pipeline split into jobs, tracker #5482 |
| P7 | [ADR 0047](adr/0047-valkey-keys-are-coordination-keys-or-cache-keys.md#rules-of-the-shared-state), section 3: GitHub is the source of truth, and Valkey holds copies, marks, ledgers and caches |
| P8, AW-G4 | [SECURITY.md](../SECURITY.md#zero-trust-security--egress-safety-principles), items 11 to 14 |
| P9 | #5427: a record that picks a tool says how to replace it |
| P10, AW-J7 | [ADR 0049](adr/0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md#units): only the webhook router and the sweep, a schedule that also reconciles, create units. No unit sets a due mark: the next sweep finds the work through `due_jobs`, and a unit name fixed by its input makes a second create get 409. [Stage Jobs](CLUSTER.md#stage-jobs) gives the name of a stage Job. |
| AW-J2 | [ADR 0048](adr/0048-job-limits-are-settings-with-soft-caps-and-hard-ceilings.md#row-modes) (the modes of a row); [ADR 0020](adr/0020-a-decision-point-is-a-unit-of-a-workflow-with-a-resolver-chain-and-a-rule-goes-before-a-decision-model.md#5-shadow-first), section 5 (the modes of a decision point) |
| AW-J3 | [CONTEXT.md](../CONTEXT.md), Roadmap step |
| AW-J4 | [ARCHITECTURE.md](../ARCHITECTURE.md#6-sre-reliability-observability--quality-gates), section 6 (Nested Time Limits) |
| AW-J5 | [CONTEXT.md](../CONTEXT.md), Branch run. #5533 adds more branch runs and a judge. |
| AW-J6 | A change of a plan step or a fix step runs first on the recorded heads of real plan pull requests of the Service (`tests/fixtures/roadmap/plan_heads/`) |
| AW-M1 to AW-M3 | [The success of the roadmap jobs](roadmap/job-success.md) |
| AW-M4 | #5494: the funnel of each item cohort |
| AW-T1 to AW-T4 | The settings `roadmap.implement.*`, `roadmap.stage.*` and `roadmap.fix_plan.*` ([docs/CONFIGURATION.md](CONFIGURATION.md)). A trial record goes in a comment on the grade issue of the job that #5173 files, and on tracker #5164 until that issue exists. |
| AW-T5 | The extra round of the stage verification pass ([What an acceptable stage score is](#what-an-acceptable-stage-score-is)) and `roadmap.stage.gate_return_extensions`. #4843 adds a fixable check before each refusal. |
| AW-T7 | [Go-live check](CLUSTER.md#go-live-check) |
| AW-L3 | [Find the cheapest model that is acceptable](#find-the-cheapest-model-that-is-acceptable) |
| AW-L4 | [SECURITY.md](../SECURITY.md#zero-trust-security--egress-safety-principles), item 13: the hosted groups and the hold on a hosted model. The task `ai.tasks.implement` names the model of `implement`. |
| AW-C1 | [The window of the plan run](roadmap/stage.md#the-window-of-the-plan-run) |
| AW-C3 | [Feasibility](roadmap/stage.md#feasibility): the stage trace gate. #5466 proposes to count the text that the request gives. |
| AW-C4 | [Measure the verification pass](#measure-the-verification-pass) |
| AW-U1 | [The tools of the planner](roadmap/stage.md#the-tools-of-the-planner) |
| AW-U4 | `devops gh` uses the command names of `gh` |
| Tool measure | `devops_cli_roadmap_tool_calls_total` counts each call by outcome, and the alert `RoadmapServiceToolUnused` names a tool with no call in 7 days ([Alerts](CLUSTER.md#alerts)) |
| AW-G1 | #5199 (the shared command gate) and the record of #5241. Until the gate exists, the runner pod is the sandbox ([CONTEXT.md](../CONTEXT.md), Runner). |
| AW-G2 | [SECURITY.md](../SECURITY.md#zero-trust-security--egress-safety-principles), item 15 |
| AW-G3 | [ADR 0049](adr/0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md#steps-and-verdicts) |
| AW-O1 | [docs/TELEMETRY.md](TELEMETRY.md#distributed-tracing--w3c-context-propagation) (LLM Content Gating) and `k8s/README.md` of dan-petty/homelab (Gateway spans) |
| AW-O2 | The result lines ([job success](roadmap/job-success.md)). #5168 adds the model calls and the cost to each line. |
| AW-O3 | #4724: read the AI spend from the gateway counter |
| Spans | The traces of the jobs are in Tempo. No command prints the trace of a job. |
| AW-E1 | [Measure the stage job](#measure-the-stage-job) |
| AW-E3 | `devops roadmap eval stage --replay` and `devops roadmap plan-recheck` call no model |
| Evals | [Prompt Benchmarking](SELF_IMPROVEMENT.md#prompt-benchmarking) gives pass@k and pass^k. `src/devops_cli/roadmap/duplicate_eval.py` and `src/devops_cli/roadmap/stage/stage_verify_eval.py` use Pydantic Evals. |
| Dashboards | [The chart rules](DESIGN.md#chart-rules) |

## Planned changes

This section is the one place that names the work of the workflow that is not built yet. When an item merges, change its line here and the text above.

| Issue | Step | What it will change |
| :--- | :--- | :--- |
| #2867 | 6 Verify | A model evaluator marks a draft ready when it matches its issue and the project rules |
| #4832 | All | The inbox lists an image digest that is not rolled. The read needs cluster credentials, which the pod of the Service does not hold |
