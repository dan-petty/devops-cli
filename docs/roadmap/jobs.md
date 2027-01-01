# The roadmap jobs

[ADR 0049](../adr/0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md) puts each roadmap job in a pod of its own, and one pure function, `due_jobs`, names the due work. This page holds the table of the jobs, the parts of a unit and the contract of a step that the record links. No job writes a due mark: the sweep and the router call `due_jobs`, and the next sweep finds each lost trigger within 5 minutes.

## The jobs

| Job | Unit of one pod | What makes it due | Detail |
| :--- | :--- | :--- | :--- |
| stage | One Ready item | The sweep, when `due_jobs` names stage for the item | [Stage](stage.md) |
| refine | One item | The sweep, when `due_jobs` names refine for the item. The row also declares an internal key for the alternatives check of a P0 or a P1 item; a round gives that key when the check was written after the read time of refine on the item and after the last success of the row (#9817, #11199). The Service makes no refine model call: it selects the items and submits one `roadmap-refine` Workflow for each (#4568). The pod runs the refine engine for the item in five phases, and only `agent` and `judge` hold the model key (#10265) | [Refine](refine.md) |
| alternatives | One item | The sweep, when `due_jobs` names the check for the item. The row declares an internal key for a new P0 or P1 item; a round gives that key when the item became eligible after the last success of the row (#11199). In the Service, the row is due every 20 minutes while an item has no check | [Alternatives](alternatives.md) |
| task | One due `type/task` item, as WorkflowTemplate `roadmap-task` (`devops roadmap step task`) | The row, when the mode of `roadmap.task` is not `off` and an item is due and unclaimed: Ready, or New with a text that no run ended on | [Task](task.md) |
| intake | One batch of at most 5 candidates, as WorkflowTemplate `roadmap-intake` (`devops roadmap step intake`, mutex `intake-<owner>.<name>`, semaphore `triage`, deadline 900 s) | The sweep, when `_intake_due` is true; a new issue (#4540) | [Intake](intake.md) |
| scoped intake | One issue, as WorkflowTemplate `roadmap-intake` (`devops roadmap step intake --item <n>`) | The router creates the unit for an `issues` `opened`, `edited` or `reopened` delivery of a managed repository, and records the delivery id after the create succeeds or gets 409 ([ADR 0077](../adr/0077-the-router-creates-roadmap-units-from-github-deliveries.md)) | [Intake](intake.md) |
| metrics and the two status pages | All repositories | The schedule `*/15 * * * *` (UTC), as WorkflowTemplate `roadmap-metrics` | [Job success](job-success.md) |
| `brain-daily`: repair (which writes the job digest of each repository), proposals, consolidate and evaluate, then one review of the brain entries and of the lessons and flags of jobs, which reads the files that a lesson, a conflict or a due entry names at the head commit | All repositories of `service.repos` (`--all-scopes`), and the owner scope for the proposals step and the review | A schedule at 20:45 UTC each day | [ADR 0072](../adr/0072-agents-keep-a-hosted-shared-project-brain-in-valkey-roadmap.md), item 6, #9640, #11723, #11724, #11742, #11863 |
| `brain-weekly`: aggregate and curate (planned) | All repositories of the brain | A weekly schedule (planned) | [ADR 0072](../adr/0072-agents-keep-a-hosted-shared-project-brain-in-valkey-roadmap.md), item 6. #4693 |
| `resolve` | At most 5 items of the repositories of the row | The schedule `15 */4 * * *` (UTC) | `openspec/specs/roadmap-resolve/spec.md` |
| `split` | At most 2 stalled items | The schedule `30 */6 * * *` (UTC) | [Split](#the-split-of-a-stalled-item) (#4819) |
| sweep | All repositories, or one repository for a webhook event | A schedule every 5 minutes; the router, which gives the event to the sweep, so the rows of that event are due (#11132) | `openspec/specs/roadmap-sweep/spec.md` |
| `watch`, `ready`, `release_comments`, `retitle` and the redelivery | Steps of the sweep | Each sweep | `openspec/specs/roadmap-watch-row/spec.md` |
| Renovate repair | One Renovate pull request that is still red `roadmap.renovate_repair.wait_hours` after it opened: one issue, with no Job and no model call | The end of each `watch` round that read GitHub with GraphQL | `openspec/specs/roadmap-renovate-repair/spec.md` |
| implement | One item, as the runner Job | The sweep, when `due_jobs` names implement for the item | [Implement](implement.md) |
| `fix-checks` | One head and one failed check of a bot pull request | `due_steps` of `watch`: the verdict FAILED, with the class test, lint, types or plan defect, or a green head whose reviews ask for a fix (the check `roadmap review`) | `openspec/specs/roadmap-fix-checks/spec.md` |
| `fix-conflict` | One base and one head of an open same-repo pull request from a trusted author or a bot | `due_steps` of `watch`: the verdict CONFLICT | `openspec/specs/roadmap-fix-conflict/spec.md` |
| review | One green pull request head, a draft too, with two reviewers and [runs that read the clone](#the-runs-of-a-review-that-read-the-clone), as Job `review-<pull>-<head>` (`-<n>` for a later try) from CronJob `devops-cli-runner` | `WatchRoundResult.review_due` when `roadmap.review.mode` is `plan` or `on` | `src/devops_cli/roadmap/review_row.py`, [Roadmap workflow](../ROADMAP_WORKFLOW.md) |
| `project-review` | Up to 3 due complete ISO weeks across `service.repos`, or one on-demand version range `A..B` | The schedule `7 * * * *` (UTC); manual submit with `-p window=A..B` | `openspec/specs/roadmap-project-review/run/spec.md` |

The sweep runs the short rows and starts the fix Jobs (#5027, #5028). The function `due_jobs` in `src/devops_cli/roadmap/due.py` incorporates `due_steps` in `src/devops_cli/roadmap/steps/watch.py` for a pull request (#5504). A CronWorkflow is not a unit, so only the router and the sweep create units.

## The parts of a unit

- **Name.** A unit name has at most 63 characters, and its input fixes it ([ADR 0022](../adr/0022-one-repository-reference-names-the-objects-labels-and-keys-of-each-repository.md)). So a repeated create gets 409.
- **Engine.** Argo Workflows in namespace `devops` ([ADR 0052](../adr/0052-argo-workflows-is-the-engine-of-the-roadmap-jobs.md)): a WorkflowTemplate for each job, CronWorkflows with `schedules`, a mutex for each item and for the intake and implement jobs of each repository, the semaphores `agent` (stage), `implement`, `refine`, `research`, `steward`, `task` and `triage`, and a deadline on each template. Before the engine step of a job, the job runs as a Job from a suspended CronJob template, and the list of Jobs is its lock.
- **Admission.** An admission policy admits only the units of the roadmap templates, with arguments only (`k8s/devops/roadmap-service/admissionpolicy.yaml`).
- **Pod.** Each pod mounts the ConfigMap of the Service, so an edit reaches the next pod and stops no running work. Each pod keeps the label `app.kubernetes.io/name: devops-cli-job`, so the network policies of the stack apply to it.
- **Keys and token.** Each pod gets only the Secret keys of its job and an installation token with the permissions of its row (`ROW_TOKEN_PERMISSIONS` in `src/devops_cli/github/app_installation.py`, #5498).
- **One container or three phases.** A step whose agent has a shell runs the phases `prepare`, `agent` and `publish` in their own containers, and the agent container holds no GitHub credential ([ADR 0061](../adr/0061-agent-containers-hold-no-github-credential.md)). A step whose model calls have no shell and no tool runs in one container that holds the model key and the App key, as `roadmap-split`, `roadmap-brain` and `roadmap-intake` do. Intake is a structured completion and decision questions, so it needs no phases. A step that gets a tool moves to the three phases.
- **A hold.** During the maintenance pause (the key `roadmap:pause`), the router creates no intake unit, and it records no delivery id for it. The next sweep finds the work through `due_jobs`. For another event the router still creates the sweep. A sweep that no person starts runs its rows during the pause, so it reads the end of the units that run, and it creates no unit (#11130). Its log line names the event (#11132).
- **Cold start.** The dependencies of the image are in layers before the project source (#4550), and a pod clones with `git clone --filter=blob:none`.

## The contract of a step

- A step is one module and one command, `devops roadmap step <name>`, and every caller uses it.
- A step writes one JSON result line (#4845). It exits 0 when it is done or has nothing to do, 1 for a typed stop, and 75 to try again later. Only exit 75 gets a retry.
- With `--dry-run`, a step sends no request.
- A short step, such as `watch` or `ready`, runs in the sweep, because a pod for each tick costs more than the work.
- `push` and `open` run in the unit of their producer: stage, implement, `fix-checks` and `fix-conflict`. `push` holds the latest default branch at each push, refuses a push that only catches up, and pushes with `--force-with-lease` on the head that its caller saw. `open` reads the open pull request of the head and the base before it creates one.

## The runs of a review that read the clone

In the review of a pull request, each reviewer and each run gets the issue, the plan, the diff, and the comments of persons with write access on the issue. So write a correction on the issue before the review starts: the implement Job and the reviewers read it there. The reviewers do not read a comment on the pull request. The checks of a plan in the stage Job get no comments.

A diff shows a part of the code only, and the diff of a plan shows none. So a reviewer that reads the diff alone cannot check what it says about the rest of the code. The phase `agent` of the Job makes model runs (`src/devops_cli/roadmap/steps/review_confirm.py`) that read the clone at the head of the pull request with `search_code`, `list_files` and `read_file`. They can write nothing.

1. **The search**, for a plan, looks for texts that stay in the repository and say the opposite after the change, and for callers that break and that the plan does not name. Its blocking claims join the statements of the review for defects.
2. **The reviewer of defects of a delivery** reads the code that the diff does not show, and reports each defect of the change and not only the first one. It makes two runs, and neither sees the other. Its reply has the strongest verdict of the two runs and the places of both. The reviewer of the issue reads the diff only.
3. **The premise run**, for a plan in the agent phase of the stage Job only (`roadmap_review_premise.md`, #12087), answers one question: can the failure of the issue occur in a real run? It follows the input of the issue from the command or the job that starts the run to the failure. Its reply names each step, who starts the run, and the code that makes each value that the failing code needs. Only the answer `no` gives a statement.
4. **The confirm run**, for a plan and for a delivery, gets each statement of the reviews that ask for a fix. The run gets each claim with the words `This does not hold:` before it. Some claims of the search name the defect themselves, so the prompt tells the run to judge the effect of a claim. It says whether the files confirm the statement, and whether the defect is blocking or small. The phase makes this run only when there is a statement.

A review keeps needs fix only for the statements that the confirm run confirms as blocking, and its text names them. When its reply leaves out a statement, the run gets one more turn. The answers of both turns count, and a statement that still has no answer counts as confirmed. A review with no confirmed statement becomes mergeable, and its text names the statements that were not confirmed. The confirm run decides only needs fix: a discard and an issue changed stand. A run that stops, fails or goes over its budget is a failed review. It gives no verdict, and the watch row starts the next review Job (at most three for one head).

Each run has the model of the task `ai.tasks.review_defects` and this budget: 60 model requests, 120 tool calls and `roadmap.review.token_budget` tokens, summed over its requests and replies. The trial on 34 plans had this cost for one run of a plan:

| Run | Input tokens (median, most) | Model requests (median) | Seconds (median, most) |
| :--- | :--- | :--- | :--- |
| Search | 3,100,000 and 6,800,000 | 47 | 375 and 684 |
| Confirm | 165,000 and 2,194,000 | 5 | 46 and 384 |

One premise run took 36 seconds (median) and 138 seconds at most, in the trial of 34 runs on 14 plans and issues (#12087).

The trial on 23 heads of pull requests with code had this cost:

| Run | Input tokens (median, most) | Model requests (median) | Seconds (median, most) |
| :--- | :--- | :--- | :--- |
| One run of the reviewer of defects | 2,000,000 and 6,700,000 | 29 | 248 and 627 |
| Confirm | 633,000 and 1,899,000 | 10 | 69 and 368 |

In that trial, two runs of the reviewer of defects found 5.3 of 16 known blocking defects, and the reviewer that reads the diff only found 1.7. No run found 8 of them, so a clean review is not proof that the change is correct.

In a call without `--phase`, each reviewer reads the diff only, because that call has no clone.

## The split of a stalled item

`devops roadmap split` files 2 to 5 parts of an item as sub-issues of it. A run can stop between any two writes, so the record of the item holds the state of the split:

| Record key | Content | Written |
| :--- | :--- | :--- |
| `split.input_hash` | The hash of the title, the text, the labels and the causes of the item at the time of the plan | Before the first part |
| `split.plan` | The plan with all parts | Before the first part, and removed after the comment on the item |
| `split.parts` | The index and the issue number of each part | After the link of each part |
| `split.filed_at` | The time of the last part | After the link of each part |

- **The marker of a part.** The body of each part starts with the hidden line `<!-- split-part item=<n> index=<i> plan=<hash> -->`, with the first 12 characters of the input hash. A run finds a part that is not on record by this line. It ignores a line that is not at the start of the body, and an issue of an author with no write access.
- **A stopped split.** An item with `split.plan` and at least one part is half split. The next run takes it, although its own parts make it a tracker. The run sends no model request, links a found part that has no parent, and files only the missing parts. When no part exists and the input hash changed, the run makes a new plan.
- **An ended split.** When the parts on record are closed, a run reports the item as `skipped` with the reason `parts_closed`. No change of the item starts a new split, because each plan holds all criteria and files delivered work again. A person closes the item or files an issue for each missing criterion.
- **A second split.** Only `devops roadmap split --item <n>` splits such an item again, with all parts new. The item needs its cause, and `roadmap.split.mode` must be `on`.

## The close-after marker of an alert issue

The incident step closes an alert issue only after the quiet alert rule of [the workflow](../ROADMAP_WORKFLOW.md) holds (#10577). A comment with the marker `<!-- devops-close-after <ISO-8601 UTC timestamp> -->` sets a not-before time (#10579). The time has the form `YYYY-MM-DDTHH:MMZ`. The Service closes the issue only after that time and only when the alert is quiet. The latest valid marker of a person with write access (`OWNER`, `MEMBER` or `COLLABORATOR`) wins, and any other marker has no effect. `devops roadmap close-after <issue> <timestamp>` posts the marker.
