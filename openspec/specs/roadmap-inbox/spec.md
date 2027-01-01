# roadmap-inbox Specification

## Purpose
How `devops roadmap inbox` lists what waits for an agent or a person on the roadmap: the pull requests of the jobs at their gates, the release pull request, blocked items, old claims and repository state, each with its age and the one step that clears it.

## Requirements

### Requirement: The inbox lists the gates of the jobs in order
`devops roadmap inbox` SHALL list, in this order: ready plan pull requests of the jobs, ready implementation pull requests of the jobs, the open release pull request, items in `status/blocked` with their cause, New items that wait on a person in refine, New items with an unapplied split, New items with an alternatives question, New items whose refine job failed, drafts of jobs that are old or have a failed check, old claims, and labels that the repository lacks.
#### Scenario: Each category
- **WHEN** the repository holds a ready plan pull request, a ready implementation pull request, a release pull request, a blocked item, a New item that waits on a person in refine, a New item with an unapplied split, a New item with an alternatives question, a New item whose refine job failed, an old draft of a job, an old claim and a missing label
- **THEN** the output lists one line for each, in the order above

### Requirement: The inbox lists each job pull request once
A pull request is a job's when the job record of an open item names it in `implement.pr` or `stage.pr`; `implement.pr` wins. A draft of a job SHALL be listed only as a draft line of the draft class.

#### Scenario: A draft of a job
- **WHEN** the record of an item names a draft pull request in `stage.pr`, and the draft is newer than `roadmap.inbox.draft_days` and has no failed check
- **THEN** the output does not list it

#### Scenario: A staged branch that became an implementation
- **WHEN** one pull request is named by `stage.pr` and by `implement.pr` of an item
- **THEN** it is listed once, as an implementation pull request

#### Scenario: A pull request that a Job holds
- **WHEN** the record of an item names a ready pull request and a runner Job that no round reported
- **THEN** the output does not list the pull request

### Requirement: Each line has the number, the age and one clearing step
Each line SHALL show the number of its issue or pull request (`-` when it has none), the time since its last update, and the one command or action that clears it. A pull request of a job SHALL be cleared by a review and a merge at its gate, the release pull request by a merge, a stopped item by the comment `implement: retry`, an old claim by `devops roadmap release`, and missing labels by `devops gh label sync`.

#### Scenario: The command of a line
- **WHEN** the inbox lists an old claim of #7 and missing labels
- **THEN** the claim line shows `#7`, an age, and `devops roadmap release 7 --repo <repo> --confirm`, and the labels line shows `devops gh label sync --repo <repo>`

#### Scenario: The cause of a block
- **WHEN** a blocked item records `implement.stopped` as `group 2`
- **THEN** its line shows `group 2` as the cause and the retry comment as the step

### Requirement: Old claims are shown, never removed
A claim SHALL be old when its issue and every open pull request whose head branch names the issue (`<type>/<issue>-<slug>`) have not changed for `CONST_ROADMAP_INBOX_CLAIM_DAYS` days. The inbox SHALL write nothing, so the inbox command itself removes no claim (idle `owner/agent` claim release is performed separately by the `recover` step).

#### Scenario: A pull request keeps a claim young
- **WHEN** an item holds `owner/agent` and its issue is 10 days old, and the pull request `feat/7-x` changed 1 day ago
- **THEN** the inbox lists no old claim for the item

#### Scenario: An idle claim
- **WHEN** an item holds `owner/human` and neither its issue nor any pull request changed for 8 days
- **THEN** the inbox lists the claim with an age of 8 days

### Requirement: Pull requests of people and agents are listed apart
Every open pull request that no job record names and that is not the release pull request SHALL be listed in a second list, after the first. A ready one SHALL be cleared by a review and a merge. A draft SHALL be shown as a draft, with `devops pr monitor` and `devops pr ready` as its step.

#### Scenario: A person's pull requests
- **WHEN** a person has one ready pull request and one draft, and a job has a ready plan pull request
- **THEN** the first list holds the plan pull request only, and the second list holds the two pull requests of the person, the draft marked as a draft

### Requirement: The inbox reads a bounded number of requests and writes none
The inbox SHALL read, for each repository it lists, the open issues, the open pull requests, the repository labels and `.github/labels.yml` once, and the newest commit of that file only when the labels differ. It SHALL read the check runs of the head commit of each open draft of a job, once for each draft. It SHALL NOT call a model, and it SHALL write nothing to GitHub or git. Its dry-run class SHALL be `request-plan`: `--dry-run` SHALL make no request and SHALL list the reads.

#### Scenario: No write
- **WHEN** the inbox runs on a store that records writes
- **THEN** the store records no write

#### Scenario: The reads
- **WHEN** the inbox runs against a store that counts reads of open issues, open pull requests and labels
- **THEN** each is read once for each repository, and no read of every issue happens

#### Scenario: A dry run
- **WHEN** `inbox --dry-run` runs with processes and sockets refused
- **THEN** the exit status is 0, the output says that no request was made, and it lists the reads and no write

### Requirement: A listing takes one request for each 100 rows
The inbox SHALL read each of its three listings, the open issues, the open pull requests and the repository labels, with one request for each 100 rows. A run for one repository SHALL send one request for each 100 open issues and pull requests, one for each 100 open pull requests, one for each 100 labels, one for `.github/labels.yml`, and one for the newest commit of that file when the labels differ. It SHALL send one request for the check runs of each open draft of a job.

#### Scenario: The requests of a run
- **WHEN** the plan of the inbox is read for one repository
- **THEN** it holds three listings that repeat for each page, one read of the labels file, one read of the newest commit of that file that only differing labels make, and one check-run read for each open draft of a job

### Requirement: The inbox lists each New item that waits on a person in refine
`devops roadmap inbox` SHALL list one line for each open New item whose `refine.next_step` is `person`, and for each one whose `refine.returned_body_hash` equals its `refine.body_hash`. The line SHALL show the number, the age, the cause and the step that clears it. It SHALL list no line when the record holds `refine.section_hash` and the refine section does not hash as it, because the next round reads that section. The read SHALL use the job record and the body of the open issues only.

#### Scenario: A question for a person
- **WHEN** an open New item records `refine.next_step` as `person`
- **THEN** the output lists one line for it, in the section "New items that wait on a person in refine"

#### Scenario: Two returns on the same body
- **WHEN** an open New item records `refine.returned_body_hash` equal to `refine.body_hash`
- **THEN** the output lists one line that says that the stage job returned it twice on the same body

#### Scenario: A refine section that refine has not read
- **WHEN** an open New item records `refine.next_step` as `person`, and the hash of its refine section differs from `refine.section_hash`
- **THEN** the output lists no refine line for it

#### Scenario: An item that waits on nothing in refine
- **WHEN** an item records `refine.next_step` as `ready` or `blocked`, is Ready, or is closed
- **THEN** the output lists no refine line for it

### Requirement: The inbox states when the Planned limit holds
`devops roadmap inbox` SHALL list one line when the count of open Planned items is at the setting `roadmap.stage.planned_limit` or over it. The line SHALL name the count, the setting, the priorities that the stage job still plans, and that a refine round still takes New items, SHALL show `-` as its number and its age, and SHALL give a way to clear it: deliver Planned items, or raise the setting. The line SHALL come after the line of the labels. Under the limit, the inbox SHALL list no such line.

#### Scenario: At the limit
- **WHEN** 2 open items are Planned, 1 closed item is Planned, and the setting is 2
- **THEN** the output lists one line that names the count 2, `roadmap.stage.planned_limit` and `P0-Critical or P1-High`, with `-` as its number and age

#### Scenario: Under the limit
- **WHEN** 1 open item is Planned and the setting is 2
- **THEN** the output lists no such line

#### Scenario: The line says that refine goes on
- **WHEN** 2 open items are Planned, the setting is 2, and a New item is in the backlog
- **THEN** the line says that a refine round still takes New items

### Requirement: The inbox reads each repository of service.repos by default
Without `--repo`, `devops roadmap inbox` SHALL read each repository of the setting `service.repos`, in its order, and list the lines of each. With `--repo`, it SHALL read that repository only. When `service.repos` is empty and `--repo` is not given, the command SHALL fail with an error that names `service.repos`, and SHALL read no repository.

#### Scenario: No repository option
- **WHEN** `service.repos` names two repositories and `--repo` is not given
- **THEN** the command reads both repositories and lists the lines of each

#### Scenario: One repository option
- **WHEN** `--repo` names a repository
- **THEN** the command reads that repository only

#### Scenario: No repository configured
- **WHEN** `service.repos` is empty and `--repo` is not given
- **THEN** the command exits with status 1 and its error names `service.repos`

### Requirement: The inbox refuses a service.repos entry that is not owner/name
An entry of `service.repos` that is not `owner/name` SHALL fail `devops roadmap inbox` before any repository is read. The error SHALL name the entry and `service.repos`.

#### Scenario: An entry that is not owner/name
- **WHEN** `service.repos` holds an entry without `/`, such as `no-owner`
- **THEN** the command exits with status 1, its error names the entry and `service.repos`, and it reads no repository

### Requirement: The inbox lists each unapplied split and each alternatives question
`devops roadmap inbox` SHALL list one line for each open New item whose `refine.next_step` is `split`, and one line for each open New item whose `refine.alternatives_asked` is set. The split line SHALL show the step that clears it, which is to split the item as the refine comment proposes. The alternatives line SHALL name the covering tool that refine decided on, and ask no answer of a person. An item MAY have one line of each class.

#### Scenario: An unapplied split
- **WHEN** an open New item records `refine.next_step` as `split`
- **THEN** the output lists one line for it, in the section of the split class, with the step that clears it

#### Scenario: An alternatives question
- **WHEN** an open New item records `refine.alternatives_asked` as the URL of a covering tool
- **THEN** the output lists one line for it that names the URL of the tool, and the step names the refine section of the item

#### Scenario: A closed item with a split
- **WHEN** a closed item records `refine.next_step` as `split`
- **THEN** the output lists no split line for it

### Requirement: The inbox lists a draft of a job that is old or has a failed check
`devops roadmap inbox` SHALL list one line, in the draft class, for each draft of a job that is older than `roadmap.inbox.draft_days` or whose head commit has a failed check run. A draft of a job that no runner Job holds is a draft of a job. A draft that is newer than the setting and has no failed check SHALL have no line.

#### Scenario: An old draft
- **WHEN** a draft of a job is older than `roadmap.inbox.draft_days`
- **THEN** the output lists one line for it, in the draft class

#### Scenario: A draft with a failed check
- **WHEN** a draft of a job that is newer than the setting has a failed check run on its head commit
- **THEN** the output lists one line for it, in the draft class, with the step that clears the failed check

#### Scenario: A draft that waits for its checks
- **WHEN** a draft of a job is newer than `roadmap.inbox.draft_days` and no check run failed
- **THEN** the output lists no line for it

### Requirement: The inbox states the age of each wait and the classes it holds
Each line whose age is over the setting `roadmap.inbox.wait_days` SHALL show a mark that the wait is over that number of days. After its title, the output SHALL start with the count of the lines of each class, before any line. The option `--kind` SHALL keep only the lines of the class it names, and the counts SHALL stay complete.

#### Scenario: An old wait
- **WHEN** a line is older than `roadmap.inbox.wait_days`
- **THEN** its line shows the mark with the number of days of the setting

#### Scenario: Counts by class
- **WHEN** the inbox lists lines of two classes
- **THEN** the output starts, after its title, with the count of each of the two classes

#### Scenario: The class filter
- **WHEN** `--kind` names one class
- **THEN** the output lists the lines of that class only, and the counts of all classes

### Requirement: The inbox lists each item whose refine job failed at the try limit
`devops roadmap inbox` SHALL list one line for each open New item whose `refine.next_step` is `failed`. The line SHALL show the number, the age, the failed check names, the count of tries and the last error, and SHALL show no question. The inbox SHALL list no line for an item whose `refine.next_step` is `retry`.

#### Scenario: A job failure at the limit
- **WHEN** an open New item records `refine.next_step` as `failed`, `refine.failed_check` as `problem_statement`, `refine.tries` as `3` and a `refine.failure`
- **THEN** the output lists one line in the section "New items whose refine job failed", with the check, the count `3` and the error, and the line asks no question

#### Scenario: A retry
- **WHEN** an open New item records `refine.next_step` as `retry`
- **THEN** the output lists no line for it

### Requirement: The inbox line names the follow command of its item
Each inbox line that is about an item SHALL hold the follow command with the number of that item, and a line whose number is a pull request's SHALL hold no follow command.

#### Scenario: A line of a blocked item
- **WHEN** A test renders the inbox of one blocked item.
- **THEN** The line of the item holds the follow command followed by the number of the item.

#### Scenario: A line of the plan pull request of an item
- **WHEN** A test renders the inbox of one item whose job record names its plan pull request.
- **THEN** The line of the pull request holds no follow command.

### Requirement: The inbox lists each item whose stage job failed
`read_inbox` SHALL return one `stage_retry` line for each open Ready item whose job record holds `stage.failed_class`. The subject of the line SHALL name the failure class, and its clearing step SHALL name `devops roadmap explain` with the number of the item and the repository.

#### Scenario: An item with a stage failure class
- **WHEN** A fake repository holds an open Ready item whose job record holds `stage.failed_class` with the value `limit_reached`
- **THEN** The inbox holds one line of the class `stage_retry`, whose subject names `limit_reached` and whose clearing step names `devops roadmap explain` with the number of the item

#### Scenario: An item with status New and an old stage failure class
- **WHEN** A fake repository holds an item with status New whose job record holds `stage.failed_class` with the value `limit_reached`
- **THEN** The inbox holds no line of the class `stage_retry`

#### Scenario: An item with no stage failure class
- **WHEN** A fake repository holds an open item whose job record holds no `stage.failed_class`
- **THEN** The inbox holds no line of the class `stage_retry`

### Requirement: The inbox line names the class and the action left of a stop
The line that `devops roadmap inbox` prints for a stopped item SHALL name the class of the failure and the action left, from the job record that the listing read.

#### Scenario: A blocked item with a class and an action left
- **WHEN** An open item holds `status/blocked` and a job record with `implement.stopped`, `implement.failure` and `implement.left_action`.
- **THEN** The subject of the line names the class, and the clear of the line names the action left beside the retry comment.

### Requirement: The inbox line of a stop with no class on record
The line of a stopped item whose record holds no `implement.failure` SHALL name the step and the retry comment, and SHALL state that the record holds no class.

#### Scenario: A stop from an earlier runner image
- **WHEN** The job record of a blocked item holds `implement.stopped` and no `implement.failure`.
- **THEN** The line of `devops roadmap inbox` names the step and the retry comment, and it states that the record holds no class.

### Requirement: The inbox line of a stop adds no read
`devops roadmap inbox` SHALL build the line of a stopped item from the job record that the listing read, and MUST send no request for it.

#### Scenario: A repository that holds one stopped item
- **WHEN** The inbox reads a repository whose one open Item holds `status/blocked`, a Priority, and a job record with `implement.stopped`, `implement.failure` and `implement.left_action`, and a second repository whose one open Item holds `status/blocked` and a Priority and no stop.
- **THEN** The paths of the requests that each run sends are the same, and no request reads one issue.

### Requirement: Trackers excluded from refine inbox lines and person causes
The inbox command SHALL exclude tracker items (`Item.is_tracker` is true) from `refine`, `split`, `alternatives`, `failed`, and `owner` lines and from `devops_cli_roadmap_inbox_items` counts for those kinds.

#### Scenario: Epic tracker with refine wait record produces no refine line or gauge count
- **WHEN** an open New item carries label `type/epic` and job record key `refine.next_step` equal to `person` or `refine.returned_body_hash` equal to `refine.body_hash`
- **THEN** `read_inbox` and `refine_wait_on_person` produce no `refine` line for it and the `refine` gauge value excludes it

#### Scenario: Sub-issue tracker with split, alternatives, failed, or owner record produces no inbox line
- **WHEN** an open item has `sub_issues > 0` or label `type/epic` and holds `refine.next_step=split`, `refine.alternatives_asked`, `refine.next_step=failed`, or an unanswered `owner_question.hash`
- **THEN** `read_inbox` produces no `split`, `alternatives`, `failed`, or `owner` line for that item

#### Scenario: Non-tracker item keeps refine, split, alternatives, failed, and owner lines
- **WHEN** an open item is not a tracker and holds one of those wait keys
- **THEN** `read_inbox` lists the matching line and counts it in `devops_cli_roadmap_inbox_items`

### Requirement: The inbox lists each open owner question
`devops roadmap inbox` SHALL list each open owner question as a line of kind `owner` with the item number, the age, the question and the command that answers it. The command SHALL be `devops gh issue comment <number> --repo <owner/name> --body-file <file>`, with the repository of the item, and it SHALL hold no `--body` option with a quoted answer.

#### Scenario: One open question
- **WHEN** One open item of repository `example/roadmap` holds an open owner question.
- **THEN** `devops roadmap inbox` shows one line with kind `owner`, the item number, the age, the question and the command `devops gh issue comment <number> --repo example/roadmap --body-file <file>`, and the line holds no `--body` option with a quoted answer.

#### Scenario: Each line names the repository of its item
- **WHEN** A test reads the inbox of repository `example/one` and the inbox of repository `example/two`, and each of the two repositories holds one open item with an open owner question.
- **THEN** the owner line of the first inbox names `--repo example/one`, and the owner line of the second inbox names `--repo example/two`.

### Requirement: The inbox lists each image digest that Argo CD has not rolled
`devops roadmap inbox` SHALL read the Argo CD Application `devops` with the credentials of the caller. It SHALL list, in the class `digest` after the class `queue`, one line for each image that the Application pins as `<image>:<tag>@<digest>` and whose tag names another digest now. The line SHALL name the image, the pinned digest and the digest of the tag, and its step SHALL be `devops argo cd applications get devops`. A registry that gives no digest SHALL give a line with its cause.

#### Scenario: A tag names another digest
- **WHEN** the Application pins an image to a digest, and the registry gives another digest for its tag
- **THEN** the inbox lists a line of the class `digest` with the image, both digests and `devops argo cd applications get devops`

#### Scenario: A pin in step
- **WHEN** the digest that the registry gives for the tag equals the pinned digest
- **THEN** the inbox lists no line of the class `digest`

### Requirement: The inbox says that the digest read needs the cluster
When the read of the Argo CD Application fails, the inbox SHALL list one line of the class `digest` that says that the read needs the cluster, with the cause, and SHALL still render the other lines. The Service SHALL gain no Kubernetes token and no other cluster credential for this line: the Service sends the gauge of the counted kinds only and makes no cluster read.

#### Scenario: No cluster connection
- **WHEN** `argocd.url` is not set, or the request to Argo CD fails
- **THEN** the inbox lists one line of the class `digest` that says that the read needs the cluster, and the lines of the other classes are the same as without it

### Requirement: The digest lines come once for each run
The digest is the state of the cluster and not of a repository, so a run SHALL list the digest lines once, under the first repository of the run, and `--dry-run` SHALL list the reads of the digest class once.

#### Scenario: Two repositories
- **WHEN** `service.repos` holds two repositories and the inbox runs with no `--repo`
- **THEN** the digest lines come under the first repository, and the second repository has none

### Requirement: The inbox lists each flagged item after its hold
`devops roadmap inbox` SHALL list, in the class `duplicate_flag`, each open item that holds the flag `intake.duplicate_of` older than 7 days and holds no staged plan. The line SHALL ask an agent to review the flag, and the class SHALL not be a counted class of the inbox gauge.

#### Scenario: The hold ended
- **WHEN** an open item holds a flag of 7 days and no plan
- **THEN** the inbox lists one line of the class `duplicate_flag` for the item

#### Scenario: The hold goes on
- **WHEN** an open item holds a flag of 6 days
- **THEN** the inbox lists no line for the item

### Requirement: The inbox lists each active change folder whose issue is not an open item
`read_inbox` SHALL return one line of the class `stale_change` for each folder directly under `openspec/changes/` of the default branch whose name is `<issue>-<slug>` and whose issue is not an open item. The line SHALL name the folder and the issue, SHALL show `-` as its age, and SHALL come after the class `queue` and before the class `digest`. A repository with no `openspec/changes/` SHALL give no line.

#### Scenario: A folder of a closed issue and a folder of an open item
- **WHEN** A fake store holds the active change folder of an issue that is not an open item and the active change folder of an open item
- **THEN** The inbox holds one line of the class `stale_change`, and its subject names the folder of the closed issue and its number

#### Scenario: A folder of an open item
- **WHEN** The active change folder belongs to an open item of the repository
- **THEN** The inbox holds no line of the class `stale_change`

#### Scenario: A repository that does not use OpenSpec
- **WHEN** The repository of the inbox holds no `openspec/changes/`
- **THEN** The inbox holds no line of the class `stale_change`, and the lines of the other classes are the same as without this read

#### Scenario: The order of the class
- **WHEN** The inbox holds a line of the class `queue`, a line of the class `stale_change` and a line of the class `digest`
- **THEN** The `stale_change` line comes after the line of the class `queue` and before the line of the class `digest`

### Requirement: The stale-change line names the read of the issue and both clearing steps
The `stale_change` line SHALL name the read of its issue with `devops gh issue view` and the repository. It SHALL name `devops openspec archive` with the folder for an issue that closed as completed, and the delete of the folder in a pull request for every other issue that is not open.

#### Scenario: A folder of an issue closed as completed
- **WHEN** The inbox builds a `stale_change` line for the folder of an issue that closed as completed
- **THEN** The line names `devops gh issue view`, `devops openspec archive` with the folder, and the delete of the folder in a pull request

#### Scenario: A folder of an issue closed as not planned
- **WHEN** The inbox builds a `stale_change` line for the folder of an issue that closed as not planned
- **THEN** The line names `devops gh issue view`, `devops openspec archive` with the folder, and the delete of the folder in a pull request

#### Scenario: A line of the class has the follow command
- **WHEN** The inbox holds a `stale_change` line for the folder `openspec/changes/7-work`
- **THEN** The line shows `#7` and the follow command of the issue

### Requirement: The stale-change read sends one request for each repository
The stale-change read SHALL send at most one GitHub request for each repository in addition to the reads that the inbox sends now, and MUST call no model. It SHALL read the entries of `openspec/changes/` of the default branch, and SHALL send no request for each folder.

#### Scenario: One run with the read and one run without it
- **WHEN** A test reads the inbox of one fake repository with the stale-change read, and then reads it again with the stale-change read skipped
- **THEN** The first run sends at most one request more than the second, and the model fake records no call

#### Scenario: A dry run
- **WHEN** `devops roadmap inbox --dry-run` runs for one repository
- **THEN** The reads that it lists hold one read of the entries of `openspec/changes/`, and it lists no write

### Requirement: Agent inbox class lists open agent items and due plan bullets
The `agent` inbox class (`InboxKind.AGENT`) SHALL list each open item whose `refine.next_step` is `agent` with its item number, its `refine.agent_command` commands in order and its `refine.agent_latest_start`, and SHALL list each `Pending an agent:` bullet of a plan archived within 30 days whose item has no comment holding `<!-- devops-roadmap-agent-result -->`. It SHALL find those items with one search of the repository's comments and SHALL read comments only for the returned issues.

#### Scenario: Open agent item and due plan bullet
- **WHEN** `read_inbox` runs against an open `agent` item and a plan archive containing a 3-day-old `Pending an agent:` plan without `<!-- devops-roadmap-agent-result -->`, one with that marker, and a 31-day-old plan, and the comment search returns the issue of the plan with the marker
- **THEN** `InboxKind.AGENT` lists the 3-day-old due plan bullet and the open `agent` item, omits the completed and 31-day-old plans, and reads comments only for the 3-day-old plan whose issue the search returned

#### Scenario: An agent line with two commands
- **WHEN** `read_inbox` runs against an open item whose record holds `refine.next_step=agent` and two commands in `refine.agent_command`
- **THEN** the inbox gives one line of class `agent` that names the item and both commands in order

### Requirement: The inbox lists each stalled item that the alert counts
`devops roadmap inbox --kind stalled` SHALL list each open item that the metric `devops_cli_roadmap_stalled_items` counts, with the same check as the metric, and no other item. Each line SHALL show the number, the age, the phase and the filter that selects the item, and SHALL name `devops roadmap explain <number>`. A run without `--kind stalled` SHALL list no line of this class.

#### Scenario: One stalled, one parked and one fresh item
- **WHEN** the repository holds a Ready item that no job takes for 48 hours and that the stage filter selects, a Ready item that no filter selects, and an item that changed phase one hour ago
- **THEN** `devops roadmap inbox --kind stalled` prints one line, for the first item

#### Scenario: No stalled item
- **WHEN** no open item is stalled
- **THEN** the output holds no section of the class `stalled`

### Requirement: The stalled list omits an item that waits behind a throttle
`devops roadmap inbox --kind stalled` SHALL use the stage and implement selection that `devops roadmap explain` reports, with the model clone of the repository, and SHALL list no item that waits only behind the stage or implement limit. It SHALL use the same check as `devops_cli_roadmap_stalled_items`.

#### Scenario: One stalled, one parked, one throttled and one fresh item
- **WHEN** the repository holds a Ready item that a stage rule leaves out for 48 hours and that the stage filter selects, a Ready item that no filter selects, a Ready item behind the stage run limit for 48 hours, and an item that changed phase one hour ago
- **THEN** `devops roadmap inbox --kind stalled` prints one line, for the rule-failed item

#### Scenario: Throttled item is omitted from the list
- **WHEN** the repository holds one old Ready item behind the stage run limit and one old Ready item that a stage rule leaves out
- **THEN** `devops roadmap inbox --kind stalled` prints one line for the rule-failed item, and its count equals the stalled count of `devops_cli_roadmap_stalled_items`

### Requirement: The stalled list omits an item with an open dependency
`devops roadmap inbox --kind stalled` SHALL use the same open-dependency check as `devops_cli_roadmap_stalled_items` and SHALL list no item whose Dependencies section or quoted dependency title names an open issue.

#### Scenario: One stalled item and one item with an open dependency
- **WHEN** the repository holds one old Ready item with no open dependency and one old Ready item whose Dependencies section names an open issue
- **THEN** `devops roadmap inbox --kind stalled` prints one line, for the first item, and its count equals the stalled count of `devops_cli_roadmap_stalled_items`

### Requirement: The inbox lists each task item that the task job takes no more
`devops roadmap inbox` SHALL list one line of the class `task` for each open, free New task item that a run left open on the same text, or that the task job filed, and for each task item whose dependencies lead back to it. The line SHALL name only the ways on that work for that case.

#### Scenario: A task that a run left open
- **WHEN** a run ended on a New task item and its text did not change
- **THEN** the output lists one line for it in the class `task`

#### Scenario: Two tasks that wait for each other
- **WHEN** the bodies of two task items each name the other item as a dependency
- **THEN** the output lists one line for each, with the path of the cycle

#### Scenario: A due task
- **WHEN** a New task item had no run
- **THEN** the output lists no line of the class `task` for it

### Requirement: The agent class sends one comment search for its due plans
The `agent` class SHALL send one search of the comments of the repository for `devops-roadmap-agent-result`, whatever the number of due archived plans, and MUST send no comment search when no archived plan of the last 30 days holds a `Pending an agent:` bullet.

#### Scenario: Three due plans and one search candidate
- **WHEN** `read_inbox` runs on an archive with three due `Pending an agent:` plans and the comment search returns one of their issue numbers
- **THEN** the inbox sends one comment search, reads the comments of that one issue, and gives a line for each of the three plans that holds no result marker

#### Scenario: No due plan
- **WHEN** `read_inbox` runs on an archive whose plans of the last 30 days hold no `Pending an agent:` bullet
- **THEN** the inbox sends no comment search

### Requirement: The agent class omits a plan only for a comment that holds the result marker
The `agent` class SHALL omit a due plan bullet only when a comment of its issue holds the full marker `<!-- devops-roadmap-agent-result -->`. A due plan whose issue the comment search returned because a comment names the marker in its text SHALL keep its line.

#### Scenario: A result marker and a comment that names the marker
- **WHEN** `read_inbox` runs with two due plans whose issues the comment search returns, one issue holding a comment with `<!-- devops-roadmap-agent-result -->` and the other holding a comment that names `devops-roadmap-agent-result` in a sentence
- **THEN** the inbox reads the comments of both issues, gives no line for the first and gives its line for the second

### Requirement: The comment search raises when it cannot complete
The comment search SHALL use the qualifier `in:comments` and SHALL raise `GitHubUnreadError` for an answer that GitHub marks `incomplete_results` or that has more results than search returns, as the body search does. `read_inbox` MUST raise that error and SHALL give no agent line of that run.

#### Scenario: A comment search answer that is not complete
- **WHEN** the comment search of the store reads an issue search answer that GitHub marks `incomplete_results` or whose `total_count` is past `CONST_GITHUB_SEARCH_MAX_RESULTS`
- **THEN** it raises `GitHubUnreadError` naming the search path and sends no later page

#### Scenario: An inbox whose comment search raises
- **WHEN** the comment search of the store raises `GitHubUnreadError` in a run of `read_inbox` on an archive with a due `Pending an agent:` plan
- **THEN** `read_inbox` raises that error and gives no line of class `agent`
