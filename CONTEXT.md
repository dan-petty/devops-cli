# devops-cli

devops-cli automates DevOps work across the GitHub repositories it manages. This glossary holds the terms specific to that work.

## Planning and releases

**Roadmap**:
The items, the milestones that agents plan them into, and the backlog, taken together. Labels and milestones on GitHub hold them (ADR 0042).
_Avoid_: plan, board

**Item**:
One unit of planned work on the roadmap, tracked as one issue and delivered by one pull request that closes it and any related items that edit the same files. An open issue becomes an item when intake places it on the roadmap: an item is an issue with a `priority/*` label. One label family holds each of its Status, Priority, Value and Effort.
_Avoid_: deliverable, card, ticket, work item, tracking issue

**Task**:
An item where no code and no test are written, such as a decision, a person-only step, a check of a live system or a record of a result. Its title starts with `task:` or `task(research):`, `task(investigate):`, `task(eval):`, `task(decide):` or `task(audit):`, and it has the label `type/task`. The scope of a task title names its kind of work. A scope that `.github/labels.yml` declares gives its `scope/*` label as for any title (`task(research):` gives `scope/research`); an undeclared one (`investigate`, `eval`, `decide`, `audit`) gives no label, and the reason comment of intake names it. `decide` ends in an ADR or a comment and `audit` is a read of items or settings that ends in a report. Intake refuses any other task scope. Planning and Implementation skip a task as they skip a tracker; it keeps its Priority, Status and milestone, and the task job, a person or an agent closes it with an evidence comment. What a task run may read and write is set in #10723.
_Avoid_: ticket, chore

**Change**:
The in-repo plan and record of one item: the OpenSpec folder `openspec/changes/<issue>-<slug>/`, with its proposal, spec deltas, design and `tasks.md`, the checklist of the change. The pull request that delivers the item writes it and archives it into `openspec/changes/archive/` in its last commit.
_Avoid_: task file, change request, plan file

**Spec**:
The living specification of one capability, `openspec/specs/<capability>/spec.md`. Only `openspec archive` writes it, from the spec deltas of the change that it archives. The pull request that archives a change can also edit the Purpose of a living spec by hand, because `openspec archive` keeps an existing Purpose.
_Avoid_: requirements document, spec file

**Changelog line**:
The Conventional Commit title of a pull request into `main`. The squash commit takes it, and release-please writes it into `CHANGELOG.md` when its type is one that the changelog shows.
_Avoid_: changelog fragment, news fragment, changelog snippet

**Durable entry**:
A brain entry that has no time to live. A workstation or a Job proposes it as a pending field, the accept step of `brain-daily` copies it into `roadmap:v1:brain-entries:<scope>`, and the hygiene step retires it only when it is stale. A client that deleted its note sends the op `tombstone`, and the accept step retires its entry and makes it private. A review verdict (approve, publish, refuse, stale, retire, supersede, confirm, restore, distinct or conflict) names the rev that it judged and changes no text. A durable entry that states a decision is a claim, not a rule (ADR 0072).

**Priority**:
An item's rank: P0 (critical), P1 (high), P2 (medium) or P3 (low).
_Avoid_: severity, category, priority category

**Value**:
How much delivering an item matters: high, medium or low.
_Avoid_: impact, benefit

**Effort**:
How much work an item takes: high, medium or low. Even a high-effort item fits in one pull request; anything bigger is split.
_Avoid_: size, estimate, story points

**New**:
An item that is not yet ready.
_Avoid_: backlog (as a status), todo, triage

**Ready**:
An item with a problem statement, acceptance criteria and an answer to every key question.
_Avoid_: refined, groomed

**Started**:
An item that is in progress, in review or done.
_Avoid_: active, claimed

**Blocked**:
An item waiting on something outside the roadmap, such as hardware, an upstream release or a decision that only the owner makes (AGENTS.md). A blocked item is not started. A stop of the implement job also blocks an item, until an agent or a person comments `implement: retry`. An agent comments it only after the fix of the cause is on the default branch, at most 1 time for each stop. The Service also clears a stop whose class a retry can fix: it continues a Job that has no result, within a limit. It also clears a stop at the plan pull request when that plan merges (see docs/ROADMAP_WORKFLOW.md). Waiting on another item is a dependency, not blocked.
_Avoid_: on hold, waiting

**Dependency**:
An item that must be delivered before another item can be.
_Avoid_: blocker, blocked-by

**Not planned**:
An item closed without being delivered. It stays on record so the same idea is recognized as a duplicate if it surfaces again.
_Avoid_: rejected, won't fix, deferred

**Milestone**:
A planning bucket that an agent sets on an issue, ordered by its due date. It never names a version, and no release reads it.
_Avoid_: release, sprint

**Backlog**:
The single prioritized pool of items in no milestone. Intake puts every new item there, and agents move items from it into milestones ([Agent Steps](SECURITY.md#agent-steps)).
_Avoid_: icebox, triage queue

**Critical fix**:
A P0 item that fixes a defect, a security advisory or a regression (a defect whose introducing commit is cited). After intake places it, the alternatives check takes it when its Priority settles, and refinement takes it after that check.
_Avoid_: hotfix, P0 item

**Release**:
A version that release-please publishes when its release pull request merges. It ships every change merged into `main` since the last release.
_Avoid_: milestone, sprint, cut

**Release pull request**:
The one pull request that release-please opens and updates on `main`. It holds the next version and its changelog section, and the shared release workflow (`release.yml`) enables auto-merge unless `hold-release` is set, or a person merges it.
_Avoid_: cut PR, release branch

**Issue lead time**:
The time from the creation of an issue to its close as completed. It is lead time from creation, not Kanban cycle time.
_Avoid_: cycle time, issue duration

## Roadmap jobs

**Candidate**:
Something that surfaced (from a person, a review of merged code, an agent or discovery) and may become an item. An open issue with no `priority/*` label is a candidate: intake has not yet placed it on the roadmap, or a person took its priority off. An issue that a bot of `roadmap.skip_authors` opened, such as the Dependency Dashboard of Renovate, is no candidate and no item.
_Avoid_: proposal, suggestion

**Intake**:
The single entry point that turns a candidate into an item: it rejects duplicates, sets priority and puts the item in the backlog.
_Avoid_: ingestion

**Duplicate**:
A candidate that asks for the same change as an item: the same result and the same acceptance criteria, so that the delivery of one delivers the other. A shared theme, goal, umbrella or file does not make a duplicate. A candidate is never a duplicate of the issue that it is split from. It is also never a duplicate of an issue that has sub-issues, because the sub-issues deliver that issue.
_Avoid_: fold, overlap

**Related item**:
An item that shares a theme, a goal, an umbrella or a file with a candidate, but asks for a different change. Intake files the candidate and links the related item from its reason comment.
_Avoid_: near duplicate, similar item

**Discovery**:
Searching outside sources for candidates and handing them to intake.
_Avoid_: research

**Refinement**:
Answering an item's key questions until it is ready.
_Avoid_: grooming

**Alternative**:
An open, maintained tool or library that covers the need of an item, in whole or in part. The alternatives check looks for one, reads its license and its last activity, and records a verdict: covers, partly, none, not-applicable, rejected or in-use. Only the job gives not-applicable, for an item in a skip class (the type test, docs, refactor, chore, ci or perf, or a fix with a stack trace); every other item gets a verdict only after a search. The model can propose two more verdicts, and the job gives each one only when the text confirms it. The verdict rejected needs an ADR in force whose rejected options alone name the tool. The verdict in-use needs a title or a body that already names the tool, or the job gives it with no proposal when the repository already uses the tool: its SBOM, its deployed files or a package that deps.dev links to the tool. A person decides what an alternative means for the item: refinement asks a person to adopt a covering tool or to keep the item with a reason.
_Avoid_: competitor, substitute

**Staging**:
Making a Ready item Staged: a branch, an OpenSpec change, and a draft pull request that plans the item and closes no issue. The pull request has the type `docs(spec)`, because a plan is no fix and adds no changelog line. The branch keeps the type of the issue. The stage agent reads the repository with the stock tools of its coder agent, and writes the change folder only. `openspec validate --strict` is the one check of the plan.
_Avoid_: scaffolding, pre-work

**Staged**:
A Ready item whose staging is done and whose staged branch is on `origin`. Its Status stays Ready until a person merges the plan, and then it is Planned. The draft pull request on its branch is the record.
_Avoid_: prepared, queued

**Planned**:
An item whose change folder `openspec/changes/<issue>-<slug>/` is on the default branch, and that has no branch on `origin`: a person merged the staging pull request. The Service sets its Status to Planned (`status/planned`) from its job record, as the single writer of that label: Ready until the plan merges, Planned after, and In Progress while a runner Job holds it. The runner Job sets In Review. It never changes a label that a person set. The stage job leaves it out, and also an item whose change is archived there. The implement job takes it: it makes the branch `<type>/<issue>-<slug>` at the default branch, with the slug of the folder, runs the groups that have an unticked task, and opens the draft pull request that closes the issue.
_Avoid_: merged plan, orphan

**Claim**:
The mark that says who works on an item now: one label of `owner/service`, `owner/agent` and `owner/human`. An item has at most one. Any actor may claim a free item with `devops roadmap claim`; `devops repos worktrees add` claims for an agent. A person's claim takes an item from the Service. The Service claims an item for the runner Job it creates, takes no item that an agent or a person holds, and releases its claim when the Job ends. A claim of an agent or a person ends a running Job at `prepare` or at `publish`, before its push. No job removes such a claim.
_Avoid_: lock, assignment

**Step**:
One task group of a staged change, which the stage job sizes so that its inputs fit a budget of tokens: the instructions of the group, the `AGENTS.md` of the repository and the routed sections of its documents, the item, the change folder and the packed files of the group. The implement job reads no group: one agent run does the whole change. A roadmap step is a different term.
_Avoid_: chunk, phase

**Draft readiness**:
The pure function that decides when any draft pull request is ready for review: stage plan, implement, agent or person. Completeness comes first (for an implement pull request, every task ticked and the change archived), then passing checks, then any extra check. The implement job, the stage row and `devops pr ready` ask it.
_Avoid_: ready check, draft gate

**Decision point**:
A named place of a roadmap job where the job picks one band of a closed set: continue, review or flag. The registry holds each point with its fixed questions, its evidence builder, what each band does and its cuts file. A resolver chain answers it: a proven rule, then the decision model that `ai.decision_model` names, then the current behavior. Its mode in `roadmap.decisions` is off, shadow or on. A point returns a band and never a text (ADR 0044).
_Avoid_: gate, judge, pilot

**Job grade**:
The measured performance of one roadmap workflow, from the result line of each attempt in Loki: `100`, `90`, `80`, `70`, `60`, `<60` or `too few` under 30 attempts. It is the floor of the success ratio of the attempts with no infrastructure cut, and `100` when each attempt is a first pass. Each grade has one owner action ([docs/roadmap/job-success.md](docs/roadmap/job-success.md)). `devops roadmap eval grades` prints it. A job grade is not a band: a band is the answer of a decision point.
_Avoid_: band, score, SLO

**Implementing**:
Taking a Staged or Planned item to a draft pull request with the final title and body: one agent run on the OpenSpec change of the item, in a checkout of its issue branch, and then the hooks of the repository on its commits. The agent reads the documents of the repository, runs the setup commands that they name, ticks the tasks, archives the change and commits its work. The job pushes the commits and writes the body that closes the issue, and then ends. In mode `on` of `roadmap.fix_checks.mode`, the watch row marks the draft ready when its checks pass, and a fix-checks Job repairs a failed check of the class test, lint or types. In each other case the row stops the item: another failed check, a check that fails or is cancelled again after its one new try, a conflict, a fix-checks Job that ended with no repair, or another mode (#6559). A run that makes no commit, or whose hooks still fail after the repair rounds, pushes nothing. A stopped item is Blocked and waits for the comment `implement: retry`. For a stop whose class a retry can fix, it waits for a continuation or a new runner image, within the limits of the Service. A person merges.
_Avoid_: building, executing

**Runner**:
The pod of a cluster Job in which the implement job runs its agent. The Service creates one Job for one item from CronJob `devops-cli-runner`. It may create several Jobs for one repository when their change sets are disjoint, and creates no second Job for an item while one runs. The shell of the agent is no security boundary, so the runner is the sandbox: the pod has no Kubernetes token, the container of the agent holds no GitHub credential, the installation token of the job names one repository, and the shell of the agent gets none of the variables of the job. The setting `roadmap.implement.in_runner` says a process is one.
_Avoid_: agent host, worker

**Unit of work**:
One pod that runs one roadmap job for one item, one issue or one batch of intake candidates (ADR 0049). Only the router and the sweep create a unit. The labels of its repository, its job and its item find it, so an item never gets a second unit. A unit judges its item again at its start, writes its marks and its failure entry, and writes no last success.
_Avoid_: task, worker, job (a job is what the unit runs)

**Sweep**:
The reconcile round that a cluster schedule starts every 5 minutes, and that the router starts sooner (ADR 0049). It runs the short rows of each repository, creates a unit of work for each job that `due_jobs` names and that has no unit, and writes the last success of each job.
_Avoid_: poll, tick, cron

**Due jobs**:
The jobs that are due for one subject, an item or a pull request. One pure function, `due_jobs`, names them from the labels, the record block, the facts of the pull request and the list of units (ADR 0049). The sweep, the router and `devops roadmap explain` call it, and no job writes a due mark. Its implementation in `src/devops_cli/roadmap/due.py` includes `due_steps` in `src/devops_cli/roadmap/steps/watch.py` for a pull request (#5504).
_Avoid_: due mark, trigger, chain, flag

**Roadmap step**:
One part of a roadmap job that runs the same way each time, such as `push`, `open`, `watch`, `ready`, `fix-checks` and `fix-conflict` (ADR 0049). Each is one module and one command of the group `devops roadmap step`, and every caller uses it. It writes one JSON result line, exits 0 (done, or nothing to do), 1 (a typed stop) or 75 (try again later), and sends no request with `--dry-run`. GitHub state is its first marker, so a second run changes nothing.
_Avoid_: step alone (a step is one task group of a plan), action, task

**Step job**:
A unit of work whose pod runs one roadmap step alone for one pull request: `fix-checks` or `fix-conflict` (ADR 0049). The watch row creates each unit directly from its due predicate (`due_steps` / `due_jobs`), with no due mark (#5027, #5028, #5482 Phase 3). A short roadmap step, such as `watch` or `ready`, is no step job: it runs in the sweep, because a pod for each tick costs more than the work. `push` and `open` run inside the unit of their producer.
_Avoid_: fix job, step pod

**Branch run**:
One of the runs of one roadmap job for one item. A job has one branch run by default, with no comparison. Only refine can have more (`roadmap.refine.branch_runs`): the proposal runs of one unit draft at the same time and write nothing, code checks each proposal, and one model call takes one proposal ([the refine job](docs/roadmap/refine.md#the-proposal-runs-of-one-item)). The unit then writes one result.
_Avoid_: candidate (a candidate is an issue that intake has not placed), variant

**Brain endpoint**:
The Deployment `brain-mcp` that serves the project brain to the agents of the workstations over streamable HTTP (`devops mcp serve --role brain`, #9693, ADR 0071). It serves 7 tools at `/brain/mcp` with its own token, `roadmap.brain.token`. Its writes are pending proposals of the origin class workstation, so only the accept step of `brain-daily` changes a durable entry. It gives the entries of each repository of `service.repos`, private ones too (#11659). A workstation uses it when `roadmap.brain.url` is set. The repository of its working folder and the private scope that a read names decide which private entries show (#9694). That repository also decides whether a write is marked private (#11655).
_Avoid_: brain server, brain API

**Project brain**:
The index of what the alternatives checks found, with the project digest, cited passages from the docs of the RAG index, the pending proposals of agents and `valkey-roadmap` caches (ADR 0071, ADR 0072, ADR 0025). The check of one item reads a digest of it before its model call. The alternatives row writes the index. The scheduled run `brain-daily` runs each day in mode `plan` (`roadmap.brain.mode`), and in that mode it changes nothing. #9640 makes the run repair the index in mode `plan`. `brain-weekly` is planned (#4693). Valkey and Qdrant hold the stores; when Qdrant or embeddings do not answer, `brain search` searches tracked Markdown in the git checkout via `git grep`. An index entry is a copy of the block of its item, and a passage is a copy of the document on `main` that its citation names.
ADR 0072 makes the brain a hosted store that local agents and agentic jobs share, build and keep. A durable insight of an agent keeps its copy in `valkey-roadmap` (ADR 0047, section Derived insights). A person decision binds only from its record on GitHub, and a brain entry that states a decision is a claim, not a rule. #9691 adds the durable entries, #9693 serves the brain to local agents, and #9696 pushes their local memory notes to it.
The `brain search` and `brain show` subcommands read the merged sources (`digest`, `docs`, `index`, `checkout`). `brain search` ranks the `docs` and `index` hits as one list with the gateway cross-encoder, and by reciprocal rank fusion when the rerank route fails (#10244). `brain add` and `brain update` write a pending proposal, and the `brain` MCP domain and the [`project-brain`](.agents/skills/project-brain/SKILL.md) skill serve both (#4671, #8888).
_Avoid_: memory, knowledge base (the knowledge base is the reference corpus of the AI commands)

**Citation**:
The pointer from a brain entry to the document text that supports it (ADR 0025): the path, a first-parent commit of `main`, the lines, a hash of the span, the class of the document in the docs inventory and the date of the commit. A generated document adds its source, and an ADR adds its status. A citation is stale when the text at the head commit no longer has the hash.
_Avoid_: reference, link, source (the source is the document that the citation names)

**Service**:
The long-running devops-cli deployment that runs the roadmap jobs when they are due, as found by webhook or by polling.
_Avoid_: runner, bot, daemon, worker

**Lane**:
One worker of the Service with its trigger queue, its clone and its listing snapshot, for each repository. It runs one round at a time. Each row of the due table has a lane of its own, named after the row, unless the setting `service.lanes` puts rows into a shared lane. Lanes do not wait for each other. [docs/CLUSTER.md](docs/CLUSTER.md#roadmap-service), Roadmap service step 17, tells how.
_Avoid_: queue, track, worker

## Retrieval

**RAG index**:
The one Qdrant collection, `devops_rag` (`<qdrant.collection_prefix>_rag`), that holds the chunks of every configured repository, with a dense vector and a `content` text index for each chunk. Public and private repositories share it. The `rag-ingest` run fills it, and `devops ai rag index` adds a local project. [ARCHITECTURE.md](ARCHITECTURE.md#6b-rag-access) tells how a search reads it.
_Avoid_: code collection, docs collection, vector store

**Task repository**:
The repository (`owner/name`, in the spelling of `service.repos`) that a RAG search serves. It comes from the run: the repository of the current scope, and then the setting `service.github_app.token_repository`. In a cluster Job, the setting comes from the pinned config file (`DEVOPS_CLI_CONFIG`) and from the environment variable that the Service sets. It never comes from the working copy. An unpinned local run also reads the project config of its working directory. There the person who runs the command owns the key and the repositories. The task repository never comes from a model or from a tool argument. The Service worker and a workstation are the two places where it applies. A search with no task repository reads public points only.
_Avoid_: target repo, project (a project is the narrowing filter of a search), scope repo

**Access filter**:
The condition that Qdrant applies in every prefetch of a fused query, and in the query of a dense-only search. The point is public, or its `project_name` is the task repository. A point with no `visibility` is hidden. Other filters of a search join it with AND. Examples are the project, the language and the document class. None of them widens what the search reads.
_Avoid_: ACL, permission check, post-filter (a check after the search drops private hits after Qdrant ranked them, so it is no access filter)

## Code review

**Finding**:
A defect at a location in the reviewed commit, reported by one of these producers: a tool, an advisory, a confirmed version fact, a rule-pack rule or a replayed sandbox observation. It carries the anchor that shows where it came from.
_Avoid_: claim, issue, alert

**Anchor**:
The record that ties a finding to its producer: a tool run's result, an advisory, a fact, a rule-pack rule or a replayed observation.

**State**:
Open, suppressed, fixed or confirmed.
- Tool runs open and fix findings.
- Reviewed project configuration suppresses them.
- Only a valid verdict of `devops review verify` or a replayed observation confirms one.
_Avoid_: status, verdict

**Verdict**:
The decision on a finding: verified (the defect is there), invalidated (a false positive), mitigated (the defect is there, but a named guard in named files limits it) or unverified (no decision yet). It records who gave it: a check, or `agent` or `human` when an agent or a person runs `devops review verify`. Sessions saved before #1150 also record the verifier model.
_Avoid_: status, resolution

**Review session**:
One review run: what was reviewed, every finding it raised and their verdicts.
_Avoid_: review run, report

**Suppression**:
A rule, with a reason and an expiry, that hides a finding. It lives in project configuration read at the base revision, or in an inline marker that already exists at the base revision.
_Avoid_: known false positive, hallucination entry

**Coverage gap**:
A file a tool did not scan, or a reference item a review or model job needed and did not get, stated in the review.

**Lead**:
An unconfirmed suggestion from a model or a matcher. It is never a finding.

**Rule pack**:
devops-cli's own Semgrep rules. Each has passing `ruleid:`/`ok:` tests, and a rule joins only when a person merges it.

## Verification

**Gate**:
A binding condition that must pass before a pull request merges.
_Avoid_: quality gate, 7-gate, 10-gate, barrier, hurdle

**Check**:
An automated test, analysis step or verification job run against a commit or pull request.
_Avoid_: test run, task, action, status

**Required check**:
A check configured in repository rulesets that must complete with a passing status before a pull request can merge.
_Avoid_: mandatory check, blocking check, required status check

**Generated document**:
A document that `DocGenerator` or the instruction generator writes: a document of class `generated` in the docs inventory (ADR 0025), such as `docs/CLI_REFERENCE.md`, which holds the command matrix. It stays in git. The pull request that changes its source regenerates it, and the `docs` row of `Static Analysis` refuses it when it is not the output of its generator. Nobody edits it by hand.
_Avoid_: reference doc, build output, artifact

## Telemetry

**Breakdown panel**:
A timeseries panel that shows metrics divided by a dimension such as pod, container or deployment.
_Avoid_: multi-series graph, split graph

**Aggregate line**:
A reference line on a breakdown panel, labeled Total (Sum) or Average (Mean), that sums or averages the lines shown by the breakdown query.
_Avoid_: baseline line, summary series

## Infrastructure

**Infra repo**:
A git repository with an Ansible inventory, its playbooks and roles, which `devops infra` manages. The setting `infra.repos` names each infra repo, its checkout and its agent access level. A command reads an infra repo at a commit that `origin` holds, by default the head of its default branch, never in the working tree of the checkout. dan-petty/homelab is one.
_Avoid_: infra environment, inventory repo

**Agent access level**:
What an agent may do on the hosts of one infra repo: `none`, `plan`, `safe` or `full`. A repo with no level is at `none`. An agent proposes a change of the level with the reviews of [Agent Steps](SECURITY.md#agent-steps), and the owner makes the edit of the devops-cli user configuration file `config.yaml` itself. It stops an agent error; it is not a security boundary.
_Avoid_: approval level, permission, trust level

**Infra plan**:
The record of one check-mode run of a playbook of an infra repo at one commit: for each host the changed tasks, the disruptive classes, the unchecked tasks and the changes with the diff hidden, and whether the run ended `ok` or `failed`. Its id is the SHA-256 of its facts, without the time. `devops infra plan` writes it under `<data dir>/infra/<owner>/<name>/plans/<id>/` with the runner artifacts. Only a plan that ended `ok` can be applied.
_Avoid_: dry run (a dry run makes no request), preview, check run

**Disruptive class**:
A change that takes a host out of service for a time, as the job events of a plan show it: `reboot`, `service-restart:<unit>` (a restart, reload or stop of a unit that `devops_infra_nondisruptive_units` does not list), `service-restart-nodrain:<unit>` (a restart of a unit that `devops_infra_restart_nodrain_units` lists, which keeps its containers, so the apply cordons the node and runs neither the drain check nor the drain) or `drain`.
_Avoid_: risky change, outage

**Unchecked task**:
A task that check mode skipped, such as a `command` with no `creates` or `removes`, so the plan does not show what it does in an apply. A task that a false `when` skipped is not unchecked.
_Avoid_: skipped task

**Infra apply**:
The run of a saved infra plan on the hosts of an infra repo with `devops infra apply`, at the commit of the plan. The hosts with no disruptive class run together. Each disruptive host runs alone in plan order: drain check, drain, fresh check, run, Ready, the health of the nodes, uncordon only when the node was schedulable before, and the critical alerts. A host whose disruptive classes are all of the class `service-restart-nodrain:<unit>` is cordoned instead: it runs the fresh check, the run, the Ready wait, the health of the nodes, the uncordon and the alerts, and skips the drain check and the drain. An agent stops before the node of its own pod, and before a control-plane node unless each disruptive class of the host is `service-restart-nodrain:<unit>`. It stops when the read of the node of the host or of the pod of the process has a problem. For a disruptive host at `full` agent access, an agent checks each single-instance CloudNativePG cluster with its primary on the node. It stops if git sets `spec.nodeMaintenanceWindow` or if Argo CD self-heal overwrites the field without `ignoreDifferences`. It opens the maintenance window before the drain check. It closes the window after uncordon and waits for the cluster to become healthy. The first failure stops it. Each apply writes one audit record, `infra.apply`.
_Avoid_: deploy, rollout, make target

**Fresh check**:
The check-mode run of one disruptive host after its drain or its cordon and before its run in an infra apply. It must show the plan of the host again, else the apply stops before the host changes.
_Avoid_: re-plan, second plan

**Drain check**:
`kubectl drain --dry-run=server` of a node before its drain. The API server checks each eviction against the PodDisruptionBudgets and changes nothing, so a drain that a budget blocks stops the apply before the node is cordoned.
_Avoid_: pre-drain, drain test

**Node command**:
One of `devops infra node drain`, `uncordon`, `restart` and `reboot`, which changes the Kubernetes nodes of the given hosts of an infra repo one host at a time, in the given order. A drain has the health gate, the drain check and the drain; a restart or a reboot also changes the host with an Ansible ad-hoc task, waits for Ready, and uncordons only a node that was schedulable before. The first failure stops it and leaves the node cordoned. Each run writes one audit record, `infra.node.<operation>`.
_Avoid_: make target, rolling restart

**Project profile**:
The facts of one repository that devops-cli reads: its type, the layout of its files and the root documents that its docs site does not publish. They merge from the field defaults, the type template in `src/devops_cli/templates/profiles/`, detection in the files of the repository and its own `.devops/project.toml`, and each value records its source. The config of devops-cli holds operational keys only, never a fact of a project.
_Avoid_: project config, repo settings, manifest

**Environment tree**:
The Kubernetes folder of an infra repo: what one cluster runs, such as its Argo CD Applications, the values of its charts and its dashboards. A command takes its root from `--k8s-dir`, else from the profile fact `kubernetes.dir` of the repository of the current folder, else of the one infra repo that gives it. The product base `k8s/devops`, which devops-cli ships, is not part of it. devops-cli holds no environment tree: the environment of the homelab cluster lives only in dan-petty/homelab.
_Avoid_: homelab config

**Managed project**:
A repository that devops-cli works on for its owner, such as a repository of the setting `service.repos`, which the roadmap jobs change. Its project profile gives its facts. Each guideline applies to it with no change, and it keeps the decisions of its own environment and product. devops-cli is a managed project too.
_Avoid_: client project, downstream repo

**Guideline**:
A rule or a method in [`docs/guidelines/`](docs/guidelines/index.md) of devops-cli that applies with no change to each managed project, such as the Kubernetes guideline. The docs site publishes it, and no managed repository holds a copy. It names no issue, date, node or path of an environment tree: the README of the environment tree holds the decisions of one environment, and a tracker issue holds its gaps.
_Avoid_: spec (a Spec is an OpenSpec capability), policy, profile
