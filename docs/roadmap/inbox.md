# The inbox

`devops roadmap inbox` lists what waits for a person. It shows the three gates of [the roadmap workflow](../ROADMAP_WORKFLOW.md) and the state that needs a person. An agent clears each line that is not a merge with the command that the line names, at most 20 lines in one run, and a second agent checks each result ([Agent Steps](../../SECURITY.md#agent-steps)). The command help gives a summary only. This page gives the rest. The rules that a test checks are in the spec named at the end of this page.

## Which repositories it reads

Without `--repo`, the inbox reads each repository of the setting `service.repos`, in its order, and lists the lines of each. With `--repo`, it reads that repository only. When `service.repos` is empty and `--repo` is not given, the command fails and names the setting. An entry that is not `owner/name` makes the command fail before it reads any repository, and the error names the entry.

## What the inbox lists

Each line has its number, its age and the one command or action that clears it. The age is the time since the last update. A line whose age is over `roadmap.inbox.wait_days` ends with the mark `(over N days)`. After its title, the output starts with the count of the lines of each class, for example `Counts by class: refine 2, split 1.` The inbox lists no line for the onboarding issue of the Service. That issue is no Item and no Candidate, and its body starts with `<!-- devops roadmap onboard -->` (#8469).

The lines come in this order of classes:

1. Ready plan pull requests of the jobs (G1), class `plan`.
2. Ready implementation pull requests of the jobs (G2), class `implement`.
3. The open release pull request (G3), class `release`.
4. Items in `status/blocked`, with their cause, class `blocked`.
5. New items that are not trackers and wait on a person in refine, one line for each, class `refine`. The line comes from the job record: the last refine round left a question for a person, or the stage job returned the item twice on the same body. An item whose refine section does not hash as `refine.section_hash` has no line, because the next round reads that section (#8478). A reply shows in the list until the next refine round. `devops roadmap explain <number>` gives the cause.
6. New items that are not trackers and hold a split that no person has applied, one line for each, class `split`. Refine proposed the split under Fit in its section of the body.
7. New items that are not trackers and whose refine round put a covering tool to a person, one line for each, class `alternatives`. The line names the tool.
8. Task items that the task job does not take before a person acts, one line for each, class `task` ([task job](task.md)). The line names the ways on. A run left the item open: the last comment of the job says what is missing, so close the item, edit its body or set `status/ready`. Or the task job filed the item: close it or set `status/ready`. Or its dependencies lead back to it: remove one of them.
9. New items that are not trackers and whose refine job failed as often as the limit allows, one line for each, class `failed`. The line names the failed checks, the count of tries and the last error, and asks no question. An item that refine will try again has no line. A body edit makes refine try again.
10. Ready items whose stage job failed, one line for each, class `stage_retry`. The line names the failure class of the last plan or write, such as `provider` or `limit_reached`. The stage job holds the item for the wait of that class and takes it again when the wait ends, so the line asks nothing of a person. `devops roadmap explain <number>` names the wait. An item in `status/new` keeps the class of its last failure with no line, because the stage job does not take a New item. A staged item clears the class.
11. Open items that intake flagged as fixed before by an issue closed as completed or a pull request merged in the last 90 days, one line for each, class `duplicate_flag`. The stage job leaves a flagged item out for 7 days. The line comes after that hold, while the item holds no plan. An agent reviews the flag: `devops roadmap explain <number>` says what holds the item. The agent closes the item as completed when the fix delivers it. Else the stage job takes the item, so the line asks nothing of a person.
12. Drafts of jobs, class `draft`. A draft of a job is listed when a check of its head commit failed in its latest run, or when it is older than `roadmap.inbox.draft_days`. An older run that a newer run of the same check replaced does not count. A newer draft with no failed check is not listed. A pull request that a runner Job holds is not listed either.
13. Claims with no activity for 7 days, class `claim`.
14. Workflow labels of the package and labels of `.github/labels.yml` that the repository lacks or holds with another color or description, class `labels`.
15. The state of the Planned queue, when the count of Planned items is at `roadmap.stage.planned_limit`, class `queue`. The stage job then plans only items with the priority `P0-Critical` or `P1-High`, and a refine round still takes New items. The line has no number and no age.
16. Active change folders under `openspec/changes/` of the default branch whose issue is not an open item, class `stale_change`. The line names the folder and the issue, and it has no age. It names the read of the issue with `devops gh issue view`, the archive of the change with `devops openspec archive` for an issue that closed as completed, and the delete of the folder in a pull request for any other issue that is not open.
17. The image digests that Argo CD has not rolled, class `digest` ([below](#the-image-digest)).
18. Open items with `refine.next_step` set to `agent` (an ordered list of at most 10 commands in `refine.agent_command`, with the line naming each command in order) and due `Pending an agent:` bullets from plans archived in the last 30 days with no `<!-- devops-roadmap-agent-result -->` result comment, class `agent`. The inbox finds the issues that hold that marker with one search of the comments of the repository for `devops-roadmap-agent-result` (`in:comments`). It reads the comments only of the issues that the search returned, because another comment can name the marker in a sentence. A line goes only when a comment holds the whole marker. The search index can hold a new comment some minutes late.

A second list holds open owner questions on items that are not trackers (class `owner`). Each line lists the item number, age, question, and the clear command `devops gh issue comment <number> --repo <owner/name> --body-file <file>`. The command names the repository of the item and reads the answer from a file, so the shell keeps each backtick of the answer as text. It also holds the other open pull requests of people and agents, class `person`. It marks the drafts.

## The counts as telemetry

The counts of the lines are the gauge `devops_cli_roadmap_inbox_items`. The gauge holds one series for each counted kind of each repository, with the casefolded `owner/name` of the repository as `repo` and the kind as `kind`. The counted kinds are `blocked`, `refine`, `split`, `alternatives`, `failed`, `stage_retry`, `claim` and `labels`, so one repository adds 8 series and seven repositories add 56. The class `queue` is not counted: it is one state of the queue and not a line for each item. The class filter of `--kind` does not change a value: the gauge counts every class of the repository.

The metrics row of the roadmap Service and `devops roadmap inbox` both send the gauge, so a dashboard reads a fresh value after each round of the Service. The metrics row sends no read that only another kind needs: the check runs of the drafts, the entries of `openspec/changes/` and the newest commit of the labels file. It reads the labels file from the clone that the rows share, which the row `watch` updates every few minutes, and from GitHub when no fetch ended in that clone in the last 15 minutes (#11680). The panel "Inbox items by kind" of the project dashboard (`k8s/devops/dashboards/project-metrics.json`) shows the counts as a bar gauge, with `sum by (kind) (last_over_time(devops_cli_roadmap_inbox_items[$__range]))`. A dashboard reads a gauge through `last_over_time`, because Prometheus finds a plain selector only within five minutes of a sample. The alert `RoadmapPersonCauseInflowHigh` of the group `roadmap-person-cause` in `k8s/devops/monitoring/prometheus-rules-values.yaml` fires when the typed person causes add more than 24 items in a day, the daily cap of one item an hour.

A dry run sends no gauge.

## How to filter and count the lines

The option `--kind <class>` keeps the lines of one class, for example `--kind split`. The class `stalled` is the exception: it holds the items that the alert `RoadmapServiceItemStuck` counts. Only `--kind stalled` reads it, because it needs the label events of each open item. The section [what the inbox reads](#what-the-inbox-reads) tells its other reads. Each line has the number, the phase, the age and the filter that selects the item, and it names `devops roadmap explain <number>`. It uses the check of the metric `devops_cli_roadmap_stalled_items`, so the list and the count agree (#10590). The line uses the selection of `devops roadmap explain <number>`. An item that waits behind the stage limit, the Planned limit or the implement limit has no line (#10771). An item with an open dependency has no stalled line (#10259). An item that waits for a date that refine recorded has no stalled line before that date (#11685). The issue of the alert `RoadmapServiceItemStuck` has no stalled line (#12214). An item whose next step is a command of an agent can have a stalled line and a line of the class `agent`: no job runs the command, so the alert sends an agent to it. The gauge `devops_cli_roadmap_inbox_items` does not count it. The counts at the top stay complete. An unknown class is a usage error that names the classes.

## Settings

| Setting | Default | Meaning |
| :--- | :--- | :--- |
| `roadmap.inbox.draft_days` | 7 | The age in days from which a draft of a job is listed, when no check of its head commit failed in its latest run. |
| `roadmap.inbox.wait_days` | 7 | The age in days from which a line is marked as old. |

## What the inbox reads

The command reads, for each repository it lists, the open issues, the open pull requests, the labels of the repository, the labels file, and the entries of `openspec/changes/` of the default branch. It reads the newest commit of the labels file only when the labels differ. It reads the check runs of the head commit of each open draft of a job, one read for each draft. It reads no closed issue. It calls no model and writes nothing to GitHub or to git. It sends the gauge of the counts, as [the telemetry section](#the-counts-as-telemetry) says.

A run sends these requests for each repository:

| Read | Requests |
| :--- | :--- |
| The open issues. GitHub lists open pull requests here too. | One for each 100 |
| The open pull requests | One for each 100 |
| The labels of the repository | One for each 100 |
| `.github/labels.yml` on the default branch | One |
| The folders under `openspec/changes/` of the default branch | One |
| The newest commit that changed `.github/labels.yml` | One, only when the labels differ |
| The check runs of the head commit of each open draft of a job | One for each draft |
| The search of the comments of the repository for the agent result marker | One for each 100 issues that the search has, and none when no archived plan of the last 30 days holds a `Pending an agent:` bullet |

`--dry-run` makes no request and lists these reads for each repository.

With `--kind stalled`, a run also reads the label events of each open item and the Jobs of the cluster (#10771). It reads the clone `model-clone` of the repository too. The clone gives the heads of `origin`, the change folders and the tracked files of the default branch. It also gives the `openspec` check of each due item. A failed read of the clone fails the command.

## The image digest

The class `digest` lists an image that Argo CD has not rolled. The digest is the state of the cluster, so `devops roadmap inbox` reads it apart from GitHub. It reads the Argo CD Application `devops` through the API of `argocd.url`, with the token of the workstation, and asks the registry of each image that the Application pins as `<image>:<tag>@<digest>` which digest the tag names now. A pin whose tag names another digest is one line. The line names the image, the pinned digest and the digest of the tag, and its step is `devops argo cd applications get devops`. A registry that gives no digest is a line with its cause.

When the cluster read fails, the class holds one line: the read needs the cluster, with the cause. A pod of the Service holds no cluster token and gets no new credential for this line, so there the line says that the read needs the cluster, and the rest of the inbox renders as before. The Service sends the gauge of the counted kinds only, so it makes no cluster read.

The digest is not of one repository. A run lists it once, under the first repository of the run, and `--dry-run` lists its reads once.

## Where the rules are

[roadmap-inbox](../../openspec/specs/roadmap-inbox/spec.md) holds the order of the lines, the line format, the age of a claim, the second list, the drafts, the splits, the alternatives, the stage retries, the marks, the counts, the class filter and the bound on the reads. [metric-instruments](../../openspec/specs/metric-instruments/spec.md) holds the gauge and its series.
