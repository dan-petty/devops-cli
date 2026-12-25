# The implement job

`devops roadmap implement` implements a Staged or Planned item. It is steps 4 to 6 of [the roadmap workflow](../ROADMAP_WORKFLOW.md). The command help gives a summary only. This page gives the rest. The rules that a test checks are in the specs named at the end of this page.

## The agent run

One agent does the whole change of an item. The module `src/devops_cli/roadmap/phases/agent.py` runs it, for the implement job and for the model fix of the [fix-checks step](../ROADMAP_WORKFLOW.md). It makes no rule about the layout of a repository, its language or its tools.

1. **The checkout.** The branch of the item is checked out, rebased onto the default branch.
2. **Warnings.** The run names what the repository lacks: a `.pre-commit-config.yaml` on the default branch, a `Makefile`, or one of the targets `install`, `lint`, `test` and `build`. A warning goes to the log of the Job, to the agent and to the comment on the pull request. It stops nothing.
3. **Git hooks.** The agent phase of a runner Job runs `pre-commit install --install-hooks`. The repository chooses the hook types with `default_install_hook_types`. A process that holds a GitHub credential installs no hook, because git gives its token to a hook that it starts. An install that fails stops the item before the first model request.
4. **The agent.** One run of the stock `Coder` of pydantic-ai, with the highest autonomy, the documents of the repository as context, and the skills of `.agents/skills`. The prompt is [`roadmap_implement.md`](../../src/devops_cli/ai/tasks/roadmap_implement.md). It tells the agent to read the documents of the repository, to run the setup commands that they name, to do the task, to test it with the commands of the repository, to tick the tasks, to archive the change with `openspec archive <change> --yes`, to commit and not to push. The message of the run holds the change folder, the title and the body of the item, and its comments, all as data.
5. **Uncommitted work.** A turn that leaves a change that no commit holds gets one follow-up turn in the same conversation.
6. **Hooks.** The run then runs the `pre-commit` and `pre-push` stages from the base to `HEAD`, with the hook configuration of the default branch, which the agent cannot change. A failed hook goes back into the same conversation, at most `roadmap.implement.repair_rounds` times.

The Job runs no other check on the work. The checks of the pull request are the authority. Only committed work leaves the run. A run with no commit stops with the last message of the agent.

**Limits.** `roadmap.implement.max_requests` and `max_tool_calls` bound the run. `request_timeout_seconds` bounds one model request. `command_timeout_seconds` bounds each `pre-commit` command of the run and the `uv lock` of the rebase. The shell of the agent has the time limits of the stock `Coder`. A run that reaches a usage limit stops with the class `limit_reached`. The deadline of the Job bounds the whole run.

**The log.** The log holds one line for each tool call, with its number, the tool and the outcome, and no argument and no output. The Service reads the end of the log to see that the Job makes progress.

**The shell.** The shell of the agent is no security boundary. It runs with a scratch home, no git credential and none of the variables of the Job. The pod is the sandbox. When the run ends, it forwards the usage errors that `devops` commands of the agent wrote to the ledger of the scratch home to job telemetry (#5453).

## The job

The job takes each Staged or Planned item that a label filter names. The setting `roadmap.implement.filter` holds the filter, and `--filter` replaces it for one run. The default is `status=ready` and `status=planned`. The Service config of [k8s/devops/configmap.yaml](../../k8s/devops/configmap.yaml) also names `type=bug`, so the Service builds bug items only (owner decision of 2026-12-23, #11153).

The effort of an item picks its pass: the job runs one pass for each value of the setting `roadmap.implement.effort`, in its order. The default is `low` and then `medium`. The first pass that takes an item supplies the run, so a medium-effort item runs only when no low-effort item is selectable. An item of high effort stays out of the default set. An explicit `--filter effort=` names one pass, and the setting does not apply to that run. The run report names the pass, and `devops roadmap explain` names the effort set and whether the fallback pass applies to an item. `--item` takes one item that is Staged or Planned, and ignores the filter and the limit.

Intake gives an effort to each item that it places, but an item that the incident step files from an alert has none. So each round of the Service gives a planned bug item with no effort the effort of the size of its plan (#11289). At most 5 tasks give `low`, 6 to 20 tasks give `medium`, and more than 20 tasks give `high`, because one Job does not finish such a plan. The round reads the size from the record `stage.size`, which the stage job writes. It takes a Ready item and a Planned item whose record names the plan pull request, so the size of a rejected plan gives no effort. It writes the label once, before it waits for a Job and before it plans. An effort that the item holds stays. An item whose plan the Service did not measure keeps no effort, and `--plan --why` lists it. The commands `--plan`, `--why`, `--item` and `devops roadmap explain` write no effort.

The job leaves out a Planned item whose title has no Conventional Commit type, or whose title summary has more than 60 characters. It judges the title before it reads the plan or makes a model request. `devops roadmap step retitle` records `retitle.fault` for a long summary or an unlisted type, and `intake` writes the new title (see [the retitle step](intake.md#the-retitle-step)).

The job also leaves out an item whose plan it cannot take. The plan must pass `openspec validate <change> --type change` on the tree at its revision: the branch for a Staged item, the default branch for a Planned item. Each item that the `## Dependencies` section of `proposal.md` names must be closed. A change whose tasks are all ticked needs no run. A Staged item whose plan is not on the default branch, and whose `tasks.md` on the plan branch names a workflow file, waits for a person to merge the plan: `publish` writes a workflow file only when the merged plan names it (#9265). The watch row marks such a plan ready for G1 inside the effort pass too. `tasks.md` can group its checkboxes as it likes. The job names the first problem in the report and in `devops roadmap explain`. No runner Job starts for such an item.

- A **Staged** item has its staged branch and draft on `origin`.
- A **Planned** item has its change folder on the default branch and no branch. The job makes the branch `<type>/<issue>-<slug>` there, with the slug of the folder. It opens the draft when the branch first holds a commit.

For each item, the job does these things in order:

1. It rebases the branch. A conflict only in the generated documents and `uv.lock` takes the side of the default branch and runs `uv lock`, and the agent hears the names of these files. Another conflict stops the item with the class `conflict` and the action `wait`. A rebase that git does not start is no conflict: the stop has the class `ci_infra`.
2. It runs [the agent](#the-agent-run).
3. It pushes the commits of the run as one commit of the bot, with a lease on the old tip. It refuses a patch that adds a link, a gitlink or `.gitmodules`, or that changes a workflow file that no code span of the merged `tasks.md` names.
4. It sets the title and the body of the pull request. When the recorded `stage.text_hash` differs from the current body hash outside its refine block and `review.text` does not equal that current hash (`plan_older`), the agent updates the change folder before it implements the code, `publish` prefers `## Summary` and then `## What Changes` over `implement.plan_summary`, and `publish` writes the read text hash into `stage.text_hash` (#8959). Otherwise the title has the type and the declared scope of the title of the issue, and the summary of the plan: the `## Summary` of the proposal, else the text after `docs(spec): plan #<issue>` (or legacy `docs(openspec): plan #<issue>`) in the subject of the commit that adds the change folder, else the first item of `## What Changes`. The summary of the title of the issue stands in when no source gives one, or when the title with the summary of the plan has more than 72 characters or holds a closing keyword. The title keeps its scope only when `.github/labels.yml` of the target repository declares the label `scope/<scope>`, or when the scope is one of `ci`, `deps`, `docs`, `main` and `spec`: another scope goes from the title, and the summary stays. A title that has no Conventional Commit type, or that is still too long, stops the item. The body is the `## What Changes` text of the proposal first, then the `## Why` text, the line `Closes #<issue>`, then the line `Change:` with the archived folder, or the active folder. When the two texts together have more than 1,000 characters, whole trailing list points or sentences go: first those of `## Why`, then those of `## What Changes`, and each section keeps one. No sentence and no code span is cut, and a code block becomes one code span. When one of each does not fit, the body holds `## What Changes` alone, or `## Why` alone when no unit of `## What Changes` fits. The body holds the title of the issue when a section is missing, is empty or holds a closing keyword, or when the first list point or sentence of each section does not fit, and the job writes a WARNING record that names the reason. It adds the labels of the new title and removes the labels of the old title that do not fit.
5. It asks `draft_readiness` with no check runs: a missing change, a task that is not ticked, or a change that is not archived where the repository uses OpenSpec stops the item with the reason.
6. It records `implement.result` as `drafted`, sets Status In Review, comments the spend on the item, and ends (#6559).

The job watches no check, marks nothing ready and never merges. In mode `on` of `roadmap.fix_checks.mode`, the watch row of the Service runs the ready path of the step `fix-checks` on the draft: the step asks `draft_readiness` and marks the draft ready when its checks pass. The watch row and the review step hold the ready mark while the current head has an open `defects` review record of an account with write access or of the bot of the Service App. A review record of an older head does not hold the draft. A later `clean` record of the same lens for the same head removes the hold. The watch row starts a fix-checks Job for a failed check whose name gives the class `test`, `lint` or `types`. Modes `off` and `plan` leave a green draft a draft. A failed or cancelled check, or a conflict with the base, has a repair owner only in mode `on`, for one of these classes, while the fix-checks unit of the head and the check has not ended with no repair. In each other case the watch row stops the item, and a person or a clear rule takes it. A cancelled check that no failed check accompanies gets one new try before the stop: the watch row pushes one empty commit on the head branch to start the checks again and writes `implement.cancel_try` (#11599). A repeated round on the same head writes nothing. When GitHub does not take the push, the row stops the item in that round, and the comment names no try. A check that is cancelled again on a later head stops the item with the class `ci_infra`, and the stop comment names the one new try.

**A stop.** A stopped item keeps nothing of the run: the job pushes nothing. It comments the step, the failed check with the end of its output, the failure class and the action left, the reason and the last message of the agent, and sets the Status to Blocked. This stop comment is the one copy of the stop report (#6194). The record keeps the step, the class, the action left, the check, the spend and the tool counts, and also the key of the step (`implement.stop_step`) and the class name of the error (`implement.stop_error`). The Job log holds one stop line with the class, the action left, the step key, the check, the error and the first line of the masked reason, cut to 300 characters. The `stopped` result line names `step` and `error` (#9275). The Service runs the item again after the comment `implement: retry`. For a stop whose class a new attempt can fix, it runs the item again with no comment. This happens after a Job that ended with no result, up to `roadmap.implement.continuations_per_item` times (default 2). It also happens after a stop at the plan pull request, when that plan merges (#11339).

**The record.** `implement.spend` holds the requests and tokens of all Jobs of the item. A retry starts from zero spend. `publish` writes `implement.published_sha` and `implement.checked_sha` with the pushed commit. It writes `implement.result` (`drafted`, `stopped`, `yielded` or `skipped`) as the last mark of its end, and `prepare` clears it. The Service reads it: a Job with no result keeps the class that its log gives.

**The comment on the pull request.** A run has one comment. Its first line is the marker of the job, and its second line holds the run id, that is the name of the runner Job (`manual` for a run that no Service started). It holds the warnings about the repository, the count of tool calls and errors, and the repair rounds. A stopped run shows the line that links the stop comment on the issue.

**Phases.** The job runs each item on three phases (#3702, #8540). `prepare` (App token, no code of the pull request) checks the claim, clones the repository into a run folder, switches to the issue branch, sets Status In Progress, and records the base and the lease. `agent` (no GitHub credential) rebases onto the base, runs the agent and writes the patch and `outcome.json`. `publish` (App token, no code of the pull request) reads them as data, masks each text, checks the claim, pushes, and writes the comments, the record and the Status. No run pushes before `publish`. The runner Job runs each phase in its own container (#3700, [Runner Jobs](../CLUSTER.md#runner-jobs)).

**Claims.** The job leaves out an item that an agent or a person claimed with the label `owner/agent` or `owner/human`. When one claims an item that a running job works on, `publish` ends the run before its push, with no push and no pull request.

## The task run profile

An item with `type/task` (#10722) needs no code. An agent that works it runs with the `task` profile (#10723). The profile reads the repository, issues, pull requests, checks and the internet through the checked fetch of `devops_cli.http.entry`. Its token set is `CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS`: `contents: read`, `issues: write` and `pull_requests: write`. The set is in `SERVICE_PERMISSION_SETS`, so the installation grant check covers it, and it needs no new App grant. The run writes issues, pull requests and comments. It pushes no file, because the token holds no Contents write. A report goes as an issue or pull request comment, or as an object-store artifact (#10725). The run changes no workflow, setting, secret, `config.yaml` or keyring entry. The row `task` of the Service works a free task ([task.md](task.md)), and an agent claims a task with `owner/agent`. The run ends with an evidence comment on the item, as `devops roadmap return` writes it.

## Where the job runs

`--confirm` runs the agent only when the setting `roadmap.implement.in_runner` is true. Only the pod of a runner Job sets it.

On a workstation, `--item <n> --confirm` starts that runner Job for the item. It uses the code of `devops k8s run-job --template runner <args>`, and follows the log of the Job. `--no-wait` prints the name of the Job. The command refuses these cases:

- An item that an agent or a person claimed.
- An item that is neither Ready nor Planned.
- A repository that has a runner Job that has not ended.

`--dry-run --item <n>` prints the Job and makes no request.

## Where the rules are

| Topic | Spec |
| :--- | :--- |
| The job: the filter, the order, the effort passes | [roadmap-implement-job/selection](../../openspec/specs/roadmap-implement-job/selection/spec.md) |
| The Job of an item: its submission, its size, its deadline | [roadmap-implement-job/runner-job](../../openspec/specs/roadmap-implement-job/runner-job/spec.md), [roadmap-implement-job/deadline](../../openspec/specs/roadmap-implement-job/deadline/spec.md) |
| The agent run and its checks | [roadmap-implement-job/agent](../../openspec/specs/roadmap-implement-job/agent/spec.md) |
| The branch, the push, the pull request | [roadmap-implement-job/pull-request](../../openspec/specs/roadmap-implement-job/pull-request/spec.md) |
| The stop of an item | [roadmap-implement-job/stops](../../openspec/specs/roadmap-implement-job/stops/spec.md) |
| The record, the spend, the metrics | [roadmap-implement-job/record](../../openspec/specs/roadmap-implement-job/record/spec.md) |
| The runner Job, its image and its policy | [roadmap-implement-runner](../../openspec/specs/roadmap-implement-runner/spec.md) |
| Claims | [roadmap-item-claim](../../openspec/specs/roadmap-item-claim/spec.md) |
