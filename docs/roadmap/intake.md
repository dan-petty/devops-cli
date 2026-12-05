# The intake job

`devops roadmap intake` turns candidates into items. It is step 1 of [the roadmap workflow](../ROADMAP_WORKFLOW.md). The command help gives a summary only. This page gives the rest. The rules that a test checks are in the specs named at the end of this page.

## What a candidate is

A candidate is one of two things:

- An open issue that has no `priority/*` label. Intake takes every such issue, or only the issues named with `--issue`.
- A new issue that does not exist yet. A caller files it with `--title` and `--body-file`. Intake labels the new issue `source/agent` when an agent files it, which is the default of `--filed-by`. A person who passes `--filed-by person` gets no such label.

Intake takes no issue that a bot of `roadmap.skip_authors` opened, and does not compare a candidate with such an issue. The default is `dan-petty-renovate[bot]`, the bot of the Renovate App: its Dependency Dashboard is a tracking issue that Renovate writes again each run. No other roadmap job takes such an issue (#6038).

A text that looks like it holds a secret is refused.

A new candidate whose title has a Conventional Commit type and a summary of more than 60 characters is refused with `--title`. An emoji counts as two. The message names the length and the limit, and intake files no issue. The stage job and the implement job leave out an item with such a title, so the filer writes a shorter summary. `devops roadmap retitle` shortens the title of an open item that already has a long summary (see [the retitle job](#the-retitle-job)).

Intake does not refuse a title whose type the branch types do not list, such as `security(ssh): ...`, also with a long summary. `devops roadmap retitle` corrects the type of the new item, and refine does not set the item Ready while the type is not listed.

## What intake writes

For each candidate, intake sets these fields on GitHub:

1. A `type/*` label and a `scope/*` label, from the Conventional Commit title. The model picks the type only for a title that has no Conventional Commit type.
2. The label `status/new`.
3. A Value label and an Effort label.
4. A reason comment, only when the labels do not show a fact: a scope that `.github/labels.yml` does not declare, the reason of a Priority other than P2-Medium or of a P0 decision on evidence, the possible original and the related item. The comment does not state the labels again.
5. The `priority/*` label, last. The item then goes to the backlog.

Existing labels stay. Intake sets no milestone, and an existing milestone on an issue stays. Assign milestones with `devops gh issue edit`.

A new candidate has a source, which is the link that its caller gives. Intake writes the line `Source: <source>` under a `## Source` heading after the body (#6451). The heading ends a Dependencies section of level 2 or lower, and the line opens with a word, so the source names no dependency, also when it names an issue as `#N` under a level-1 Dependencies heading. A retry of a run that stopped after it filed the issue also finds an issue of the form from before #6451, which ends with the `Source:` line and no heading.

### Priority criteria

The triage model and Jev choose one of four priority values: `P0-Critical`, `P1-High`, `P2-Medium` and `P3-Low`. The triage model is the model of the task `ai.tasks.intake` (variable `DEVOPS_CLI_AI_TASK_INTAKE_MODEL`), a task of intake alone (#5903). The old task `ai.tasks.triage` does not move it.

A candidate receives `P0-Critical` when it meets at least one of these criteria:

- It causes a user-facing problem on a website or a service.
- It causes data corruption.
- It causes a violation of the SLI/SLO thresholds for SRE standards.
- It is a live critical security vulnerability or defect.
- It causes service jobs to fail.
- It blocks another P0 issue.
- It causes CI to fail or be very slow.

A candidate receives `P1-High` when it meets at least one of these criteria:

- It causes increased error rates or performance degradation.
- It causes an increased need for retries or multiple attempts.
- It causes increased AI spend without an equivalent benefit to task performance.
- It blocks another P1 issue.
- It is a live high security vulnerability or defect.

A candidate that has no urgent impact receives `P2-Medium` or `P3-Low`. Verified evidence (a commit SHA, a failed run ID or an advisory ID) from a trusted author can also confirm `P0-Critical`.

## Duplicates

The model compares each candidate with the items and with the issues that a person closed as not planned. It does not compare a candidate with an issue that has sub-issues, because the sub-issues deliver that issue.

To find the nearest items, intake embeds each item and each candidate. For an item, it embeds the title and the text that a person wrote. That text is the body without the block of the alternatives job and without the section of refine, as in the consolidation job. The text of a job is no sign of a duplicate. The shortlist that the model reads holds the same text. The embedder looks for each vector in the memory of the process, then in Valkey, then in the file `ai/embeddings.db` under the data directory. Only the texts that no cache holds go to the embedding model. The file keeps the vectors between two runs, so a run sends only the texts that changed since an earlier run. Its key is the provider, the model name that the request sends and the SHA-256 of the text, so a changed text, another model or another provider is a miss. A stored vector with a length that differs from the length of the model is a miss too. The file is a cache only: you can delete it at any time. A run removes each vector that no run used for 30 days.

The model can name a possible duplicate. Intake then places the candidate as usual, and the report and the reason comment name the possible original for an agent to close. An agent closes a duplicate only when a second agent agrees, at most 20 issues in one run ([Agent Steps](../../SECURITY.md#agent-steps)). Intake never closes an issue and never drops a candidate. This holds for a new candidate too: intake files it even when it is a possible duplicate.

The comparison also holds the issues closed as completed and the pull requests merged in the last 90 days, with the same embeddings. When the model names one of them as the same change, intake records the flag `intake.duplicate_of` in the job record, in the same write as the Priority. The flag holds the number of the issue or the pull request and the time. A pull request flags only when it changed a path that the candidate names in its title or body, so a shared theme is no flag. The stage job leaves a flagged item out for 7 days, and `devops roadmap inbox` lists the item after that hold for an agent review of the flag ([inbox](inbox.md)). Intake sends no close request for a flagged item.

A run can stop after it filed a new candidate. The next run finds the open issue that has the same title and body, and places that issue. It files no second issue.

To keep an issue off the roadmap, close it as not planned:

```text
devops gh issue close <number> -r 'not planned'
```

## Jev for the proposal

The setting `roadmap.intake.jev` has three values (ADR 0019). `off` is the default and makes no Jev request. `shadow` keeps the `triage` model for every label and every flag, and records what TypeSafe Jev (`typesafe/jev-1.14`) would answer. `on` asks Jev for the fields of the proposal in place of the `triage` model. Jev must not decide yet: on the 25 closed issues of `devops roadmap eval jev` it ties the `triage` model on type, and it is behind on priority, Value and Effort. Use `shadow` to measure it on real new issues. A config file is read as YAML 1.2 ([configuration reference](../CONFIGURATION.md)), so `jev: off` and `jev: on` with no quotes are the modes `off` and `on`. A bool, such as `jev: true`, is not a mode, and the settings do not load.

One request holds a question for each field that has a fixed list:

| Field | Question | Answer |
| :--- | :--- | :--- |
| Type | Pick one of the `type/*` labels of the package (`roadmap/workflow_labels.py`). Asked only when the title and the issue give no type. | The label |
| Priority | Pick one of `P0-Critical`, `P1-High`, `P2-Medium` and `P3-Low`. | The priority |
| Value, Effort | Score a rubric of three levels. | The level, rounded |
| Duplicate | One yes/no question for each nearest item. | A possible original, when the probability reaches 0.90 |

### Mode `on`

Jev writes no text, so the reason lines say which option Jev chose and how sure it was. Jev gives no evidence for a P0 and no related item. The proposal goes to the same checks as the proposal of the `triage` model, so the checks decide which values stand, and a flagged duplicate only flags: the candidate is still placed.

Intake uses the `triage` model for the whole proposal when a Jev request fails, times out after 30 seconds, or gives a choice or score with a confidence below 0.60. The counter `devops_cli_roadmap_intake_jev_fields_total` shows, for each field, how often Jev (`jev`) or the fallback (`fallback`) gave it.

Do not set `on` before `devops roadmap eval jev` shows that Jev flags no more false duplicates than the `triage` model, and before the shadow report supports it. The command runs both models on the duplicate cases and on 25 closed issues with the labels a person set, and stops before its first call when it needs more calls than `--max-calls`. With `--min-confidence`, it counts a Jev answer below that confidence as no answer, as intake does at 0.60; the default 0 takes every answer to measure what Jev knows.

### Mode `shadow`

After the `triage` model answers and the checks of intake accept the reply, intake asks Jev the same questions, one request for each candidate (about 0.0001 USD). This Jev call sends the text of the title and the issue to OpenRouter through the Jev pass-through `/v1/systemone`, also when `ai.tasks.intake` runs on a local model in the cluster, and the pass-through cannot set `data_collection`, so the OpenRouter account privacy setting applies. Intake refuses a candidate that holds a secret before it sends any model call. Jev changes nothing: no label, no flag and no comment come from it. A Jev error or timeout changes nothing too. It only counts.

Intake records the observation in the job record of the issue, as the mark `intake.jev_shadow`, in the same write as the Priority. The mark is compact JSON that holds the time of the proposal and, for each field, three values: the Jev answer, its probability, and the `triage` answer. For the duplicate, the Jev answer is the nearest item that reaches 0.90 (or empty), the probability is the highest one of any nearest item, and the `triage` answer is the possible original that intake took (or empty). The probability is from 0 to 1: the report counts a mark with another value as unreadable and goes on. The mark holds no text of the issue. A candidate that Jev could not answer has no mark.

Shadow counts in the same counter as mode `on`, `devops_cli_roadmap_intake_jev_fields_total`, with its own values of the label `outcome`: `agree`, `differ` and `jev_error`. The label `field` is type, priority, value, effort or duplicate. Mode `shadow` writes at most 15 series for each pod, mode `on` at most 10, and the counter has at most 25.

To read the records, run:

```text
devops roadmap eval jev --from-shadow
```

The command reads every issue of the repository (GitHub reads, no model request, no write). For each field it prints how often Jev and the `triage` model agree, how often each equals the label the issue holds now, how often only one of them does, and how often Jev is right in each band of its probability (below 60%, 60 to 75%, 75 to 90%, 90% and above). For the duplicate it counts the flags of each model against the issues that GitHub shows closed as a duplicate. The final label is a weak truth: intake writes the `triage` label, and a label that no person changed counts as final. Read the columns "only Jev" and "only triage" first.

## The issue listing

Intake compares each candidate with every item and with every issue closed as not planned, so each run needs every issue of the repository. Intake keeps a snapshot of the issue listing in `roadmap/listing/<owner>/<name>.json` under the data directory: `devops roadmap intake` on a workstation, and the intake rounds of the lane of `intake` and the scoped intake of each delivery in the Service, on its volume. The snapshot holds the parsed record of each issue and pull request, the schema key of the records, the time of its last full read and a watermark. The schema key is the first 16 hex characters of the sha256 of the JSON schema of `IssueRecord`, so a release that keeps the record schema keeps the snapshot.

- A run reads only the issues and pull requests that changed since the watermark: `state=all`, `sort=updated`, `direction=desc` and `since=<watermark>`. Each changed issue replaces its record, so intake parses only the bodies of the changed issues. When 100 or fewer issues changed, the read is one request.
- The new watermark is the earlier of the start of the read and the newest `updated_at` that GitHub gave, less 60 seconds. Thus a local clock ahead of GitHub's clock skips no change.
- GitHub does not move the `updated_at` of a parent when a sub-issue joins or leaves it. A changed issue that joined or left a parent moves the sub-issue count of that parent by one.
- A run reads the whole listing and writes a new snapshot when neither its local file nor the shared tier (below) keeps a fit snapshot, and on `--full`. A snapshot is fit when it can be read, its schema key is the current one, and its last full read is younger than 24 hours. The full read removes an issue that left the repository.
- The snapshot is a copy of GitHub, which stays the source of truth. A snapshot that intake cannot read or write gives a warning. A failed write keeps the earlier file, because intake writes a temporary file and renames it.

In the Service, the lane of `intake` runs its intake rounds and the scoped intake of each delivery one at a time, so one writer keeps the snapshot of each repository. Thus a scoped round with a kept snapshot sends one listing request when 100 or fewer issues changed. The poll still reconciles each change that moved an `updated_at` (ADR 0017), and the full read of each day removes an issue that left the repository. Each other lane has its own snapshot file, in `listing-<lane>` of the state directory, which only its worker writes (#4854, #5553). The lanes of one process share one parsed snapshot of each repository: a read starts from the snapshot that a lane of the process loaded or kept, loads its file only when the process holds none, and writes its file only when the listing changed. A round that changed nothing still checks the visibility and renews the shared copy. Each local file sits under a shared copy of each public repository in the cache Valkey `valkey-devops` (`TieredSnapshotStore` in `src/devops_cli/roadmap/stores/listing_shared.py`, #4668). A run takes the fit copy with the newer watermark, so a pod with no local snapshot reads only the changes since the shared watermark. A writer replaces the shared copy only when its watermark is not older. The lanes of the Service share one store, which keeps the records of the last shared copy that it wrote or read, so a lane takes a copy that another lane wrote with no scan of Valkey. Two lanes that load one repository at the same time share one scan, and a save compresses only the records that it sends. A save of the records that the shared copy already holds sends no record, so a round of a lane of a quiet repository sends only reads of `meta` and one TTL command to Valkey. While Valkey is down, a run reads and writes its local file only. The shared tier holds no copy of a private repository until `valkey-devops` has role ACL users (#4704). A private answer of the visibility read removes the shared copy, and a process keeps a public or a private answer for 30 minutes. A failed read of the visibility gives an unknown answer: the round does not use or write the shared copy, and reads the visibility again after 60 s (#6611). A save comes only after a public answer, so an unknown answer removes a copy whose last save is older than 30 minutes, and leaves a fresher copy. Valkey checks the age again when it removes the copy, so a save during the visibility read keeps the copy. Thus a round removes the shared copy of a repository that became private at most 1 hour after the change, at the first run after that: the bound that the owner accepted on 2026-11-21. A save whose records pass 128 MiB of JSON, the total bound of one load, writes no shared copy. `devops_cli_brain_reads_total{store="snapshot"}` counts where each load came from: `local`, `shared`, `source` for a full read, `fallback` when the shared tier fails or its copy is a miss, `private`, and `unknown` for a failed visibility read. `devops_cli_brain_writes_total{store="snapshot"}` counts `private`, `unknown`, `removed` for a copy that a private answer or a stale unknown answer removed, and `oversize` for a save past a bound. `devops_cli_brain_github_requests_saved_total` counts the listing pages that a shared copy saved.

## A failed write

A write of GitHub can fail for one candidate, for example with a status 502. Intake skips that candidate, places the others, and then the run fails and names it.

The Service keeps the failure in its intake record, beside `schedule.json`, and not in the job record of the issue. The issue is a candidate, not an item, so it gets no mark. The record holds the step (`place`), the failure class (`ci_infra` for an error of GitHub), the count of failures in a row and the time of the last one. The next rounds leave the candidate out until the wait of the class has passed (`RETRY_AFTER` in `roadmap/failure.py`: 1 hour for `ci_infra`). They make no triage call and no embedding call for it, and the candidate does not make intake due. After the wait, intake decides the candidate again. A candidate that is placed, closed or no candidate any more loses its entry. A change that a person made to the Item while the job worked is no failure and leaves no entry. A webhook update of the issue keeps the wait, and `devops roadmap intake` keeps no record, so it waits for nothing.

## When the Service runs intake

The Service runs intake as the row `intake`, in a lane of its own. A webhook delivery of `issues` `opened`, `edited` or `reopened` runs intake of its one issue at once (ADR 0017). The poll runs the whole job when one of these is true:

- The last run is as old as its interval or older: `roadmap.intake.interval_minutes`, 29 minutes by default, or `roadmap.intake.backlog_interval_minutes` while the last run counted `roadmap.intake.backlog_threshold` or more candidates (#5470).
- An issue reopened since the last run.
- The last run left a fresh candidate.
- The repository has an issue newer than the newest issue that a run saw.

The issue events report no opened issue, so the poll reads the newest issue from the first page of the issue listing, newest first, 10 entries a page. The read is conditional, so a page that did not change costs a 304. A pull request does not count. An issue that 10 or more newer pull requests push off the page waits for the interval of the row. The intake record keeps the newest issue that a run saw, as it was when the run started. A scoped update does not change it, so the poll still runs intake when a delivery of an older issue was lost. When a scoped update already decided the new issue, the run does not decide it again and sends no model request for it.

## The three modes

| Flag | What the run does |
| :--- | :--- |
| `--dry-run` | Makes no request to GitHub or to a model. It prints the requests that a run makes. |
| `--plan` (the default) | Reads GitHub and calls the model. It writes nothing. It prints each planned change and what the run spent. |
| `--confirm` | Plans as `--plan` does, then makes the writes. |

## The retitle job

`devops roadmap retitle` shortens the title summary of open items that has more than 60 characters. The stage job and the implement job leave out such an item. The job also corrects a title type that the branch types do not list. The stage job leaves out an item with such a type, because its branch has no type.

- It takes the open items whose title has a Conventional Commit type and a summary of more than 60 characters, and the open items whose title type is not listed, also with a short summary. It takes the lowest number first, at most `--limit` (25) in a run. `--item` names one item.
- For a listed type, it keeps the type and the scope and writes only the summary. The new title is one line in the form `<type>(<scope>): <summary>`, and its summary passes `summary_problems` of `src/devops_cli/roadmap/pull_form.py`.
- For an unlisted type that has a correction in the table of `src/devops_cli/roadmap/commit_title.py`, it writes the correction in place of the type and the scope, and keeps the summary: `security(ssh): x` becomes `fix(security): x`. It makes no model call for a short summary. It shortens a long summary of the corrected title in the same run, as for a listed type. When it cannot shorten it, it writes the corrected title with the old summary, and a later run shortens it. The comment names the old type and the types of the project.
- For an unlisted type that has no correction, it does not change the title. It comments once with the type and the types of the project, and an agent edits the title to one of those types. A second agent checks the new title.
- A Planned item takes the summary of the title of its plan pull request (`plan #<issue> <summary>`), which its job record names. The job makes no model call for it. When that title gives no valid summary, the job leaves the item and comments the reason once.
- Another item gets one request to the `triage` model, and one more with the faults of the first reply. A reply that fails twice leaves the item.
- It leaves a title that someone changed after the last comment of a job. It reads the title changes on the timeline of the item. When that title has an unlisted type, it comments once with the type, because the stage job cannot take the item.
- When it leaves an item (a person's edit, no plan title, no usable reply of the model, or a type with no correction), it writes the mark `retitle.skipped` once. It also writes one warning log line with the reason key: `invalid-title-type` for an unlisted type, else `long-title`. The value of the mark is a hash of the title, the body and the `stage.pr` mark. The selection leaves the item out while the hash holds, so a later round reads nothing of it and makes no model request for it. A change to the title, the body or `stage.pr` selects it again. A comment does not.
- Without `--confirm` it prints the new titles and writes nothing. With `--confirm` it writes each title and one comment with the marker `<!-- devops roadmap retitle -->`. `--dry-run` makes no request.
- The Service runs the job as the row `retitle`, in a lane of its own. The row is due on a first run and every 61 minutes. The stage Jobs that the lane of `stage` submits read the new titles. Each run takes at most 25 items and writes as `--confirm` does. The row needs no clone.

## Where the rules are

| Topic | Spec |
| :--- | :--- |
| Duplicate verdict, report lines, no close, retry of a stopped run, the source of a part | [roadmap-intake-duplicates](../../openspec/specs/roadmap-intake-duplicates/spec.md) |
| Type and scope labels from the title | [roadmap-intake-title-labels](../../openspec/specs/roadmap-intake-title-labels/spec.md) |
| What the reason comment holds | [roadmap-intake-reason-comment](../../openspec/specs/roadmap-intake-reason-comment/spec.md) |
| The reply of the model | [roadmap-intake-reply-schema](../../openspec/specs/roadmap-intake-reply-schema/spec.md) |
| The snapshot of the issue listing and the read of the changed issues | [roadmap-intake-listing](../../openspec/specs/roadmap-intake-listing/spec.md) |
| Intake of one issue on an `issues` event of GitHub | [roadmap-scoped-updates](../../openspec/specs/roadmap-scoped-updates/spec.md) |
| The disk cache of the embeddings | [embedding-disk-cache](../../openspec/specs/embedding-disk-cache/spec.md) |
| Jev for the proposal fields, and the comparison with the `triage` model | [roadmap-intake-jev](../../openspec/specs/roadmap-intake-jev/spec.md) |
| The evaluation of the duplicate verdict | `devops roadmap eval intake`, in [roadmap-intake-duplicates](../../openspec/specs/roadmap-intake-duplicates/spec.md) |
