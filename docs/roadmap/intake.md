# The intake job

`devops roadmap intake` turns candidates into items. It is step 1 of [the roadmap workflow](../ROADMAP_WORKFLOW.md). The command help gives a summary only. This page gives the rest. The rules that a test checks are in the specs named at the end of this page.

## What a candidate is

A candidate is one of two things:

- An open issue that has no `priority/*` label. Intake takes every such issue, or only the issues named with `--issue`.
- A new issue that does not exist yet. A caller files it with `--title` and `--body-file`. Intake labels the new issue `source/agent` when an agent files it, which is the default of `--filed-by`. A person who passes `--filed-by person` gets no such label.

Intake takes no issue that a bot of `roadmap.skip_authors` opened, and does not compare a candidate with such an issue. The default is `dan-petty-renovate[bot]`, the bot of the Renovate App: its Dependency Dashboard is a tracking issue that Renovate writes again each run. No other roadmap job takes such an issue (#6038). Intake compares no candidate with the onboarding issue of the Service. The body of that issue starts with `<!-- devops roadmap onboard -->`, and no roadmap row takes it (#8469).

A text that looks like it holds a secret is refused.

A new candidate whose title has a Conventional Commit type and a summary of more than 60 characters is refused with `--title`. An emoji counts as two. The message names the length and the limit, and intake files no issue. The stage job and the implement job leave out an item with such a title, so the filer writes a shorter summary. The sweep step `retitle` marks a long summary with `retitle.fault`, and `intake` shortens the title (see [the retitle step](#the-retitle-step)).

Intake does not refuse a title whose type the branch types do not list, such as `security(ssh): ...`, also with a long summary. The sweep step `retitle` marks `retitle.fault` for an unlisted type, `intake` writes the new title, and refine does not set the item Ready while the type is not listed.

## What intake writes

For each candidate, intake sets these fields on GitHub:

1. A `type/*` label and a `scope/*` label, from the Conventional Commit title. The model picks the type only for a title that has no Conventional Commit type. The type `task` (`task:`, `task(research):`, `task(investigate):`, `task(eval):`, `task(decide):`, `task(audit):`) marks an issue where no code and no test are written, and gives the label `type/task`; its scope names the kind of work. A declared scope gives its `scope/*` label as for any title, so `task(research):` gives `type/task` and `scope/research`, and `task(eval):` gives `type/task` and no scope label, with the reason comment of intake naming the undeclared scope (`undeclared_scope`). `devops roadmap intake` refuses any other task scope and lists the five. The model is not offered `type/task`: a person or an agent that files a task writes the `task(...)` title, and intake takes the type from it (#10727). The prompts of split and refine name the `task` title and its five scopes, so a part that needs no code gets a `task(...)` title. A retitle keeps the `task` prefix. The refine, stage, implement, split, resolve and alternatives jobs skip a `type/task` item with `Item.is_task`, as they skip a tracker, and the stall check does not count it. What a task run may read and write is set in #10723.
2. The label `status/new`.
3. A Value label and an Effort label.
4. A reason comment, only when the labels do not show a fact: a scope that `.github/labels.yml` does not declare, the Priority reason when the final Priority is not P2-Medium or when the proposal cites evidence, names a checked or refused urgency fact, or is capped from P0 or P1, the possible original and the related item. The comment does not state the labels again.
5. The `priority/*` label, last. The item then goes to the backlog.

Existing labels stay. Intake sets no milestone, and an existing milestone on an issue stays. Assign milestones with `devops gh issue edit`.

For an open Item that already has a `priority/*` label, no `status/*` label, and no `owner/*` label (such as a reopened Item), the intake row writes `status/new` and the record Status `New` through `write_status` without calling a model (#8980).

A new candidate has a source, which is the link that its caller gives. Intake writes the line `Source: <source>` under a `## Source` heading after the body (#6451). The heading ends a Dependencies section of level 2 or lower, and the line opens with a word, so the source names no dependency, also when it names an issue as `#N` under a level-1 Dependencies heading. A retry of a run that stopped after it filed the issue also finds an issue of the form from before #6451, which ends with the `Source:` line and no heading.

### Priority criteria

The triage model returns urgency facts (`priority_facts`, each with a criterion key and a verbatim quote from the candidate text) and a fallback priority (`P0-Critical`, `P1-High`, `P2-Medium` and `P3-Low`); Jev does not. The triage model is the model of the task `ai.tasks.intake` (variable `DEVOPS_CLI_AI_TASK_INTAKE_MODEL`), a task of intake alone (#5903). The old task `ai.tasks.triage` does not move it.

Code checks each urgency fact against the title and full body (and for `blocks_p0` / `blocks_p1`, confirms that the item blocks a matching-priority issue under a `Dependencies` heading). Code then computes the Priority in this order: a passing P0 fact gives `P0-Critical`; otherwise confirmed evidence gives `P0-Critical`; otherwise a passing P1 fact gives `P1-High`; otherwise a model `P0-Critical` caps at `P1-High`; otherwise a model `P1-High` caps at `P2-Medium`; otherwise the model's `P2-Medium` or `P3-Low` stands. The reason comment records every checked and refused fact and any cap.

A candidate receives `P0-Critical` when it meets at least one of these criteria:

- `user_facing_problem`: It causes a user-facing problem on a website or a service.
- `data_corruption`: It causes data corruption.
- `slo_violation`: It causes a violation of the SLI/SLO thresholds for SRE standards.
- `live_critical_security`: It is a live critical security vulnerability or defect.
- `service_jobs_fail`: A Service job or a production CronJob does not do its task. An audit job that reports a finding is not a failed job.
- `blocks_p0`: It blocks another P0 issue under a `Dependencies` heading.
- It causes CI to fail or be very slow: `ci_fails` means a required check fails on `main` or on a pull request (a manual after-merge check is not a CI failure), and `ci_slow` means a required check averages more than 6 minutes (the 5 minute limit and the 1 minute tolerance of `AGENTS.md`; one slow run is not an average).

A candidate receives `P1-High` when it meets at least one of these criteria:

- `error_rate_degradation`: It causes increased error rates or performance degradation.
- `retries`: It causes an increased need for retries or multiple attempts.
- `ai_spend`: It causes increased AI spend without an equivalent benefit to task performance.
- `blocks_p1`: It blocks another P1 issue under a `Dependencies` heading.
- `live_high_security`: It is a live high security vulnerability or defect.

Four counterexamples do not qualify as P0 or P1 facts: a latent risk is not live, a feature that never worked is not a regression, the severity of an incident does not move to its fix item, and a working fallback is not a degradation.

A candidate that has no urgent impact receives `P2-Medium` or `P3-Low`. Confirmed evidence (a commit SHA, a failed run ID or an advisory ID) verbatim in the text or attached by the caller can also grant `P0-Critical`: an agent-filed item needs no author trust test, while any other item requires an author with write access.

`devops roadmap eval intake --priority` tests these rules with the intake model on the 17 cases of `src/devops_cli/roadmap/intake_priority_cases.json`. The 13 cases of `dan-petty/devops-cli` are public issues, with the title and the body as filed. The 4 cases of `example/platform` are invented, and the repository name shows it:

| Invented case | Rule that it tests | Correct Priority |
| :--- | :--- | :--- |
| `example/platform#101` | A manual after-merge check that fails is not a CI failure, and an increased error rate is a P1 fact. | `P1-High` |
| `example/platform#102` | A feature that never worked is not a regression. | `P2-Medium` |
| `example/platform#103` | The severity of an incident does not move to its fix item, and a queue that stays slow is a P1 fact. | `P1-High` |
| `example/platform#104` | A production CronJob that stops before it does its task is a failed job. | `P0-Critical` |

## Duplicates

The model compares each candidate with the items and with the issues that a person closed as not planned. It does not compare a candidate with an issue that has sub-issues, because the sub-issues deliver that issue.

To find the nearest items, intake embeds each item and each candidate. For an item, it embeds the title and the text that a person wrote. That text is the body without the block of the alternatives job and without the section of refine, as in the consolidation job. The text of a job is no sign of a duplicate. The shortlist that the model reads holds the same text. The embedder looks for each vector in the memory of the process, then in Valkey, then in the file `ai/embeddings.db` under the data directory. Only the texts that no cache holds go to the embedding model. The engine writes each successful batch to `ai/embeddings.db` when its reply returns, so a failed call keeps the vectors of its completed batches. The file keeps the vectors between two runs, so a run sends only the texts that changed since an earlier run. Its key is the provider, the model name that the request sends and the SHA-256 of the text, so a changed text, another model or another provider is a miss. A stored vector with a length that differs from the length of the model is a miss too. The file is a cache only: you can delete it at any time. A run removes each vector that no run used for 30 days.

The model can name a possible duplicate. Intake then places the candidate as usual, and the report and the reason comment name the possible original for an agent to close. An agent closes a duplicate only when a second agent agrees, at most 20 issues in one run ([Agent Steps](../../SECURITY.md#agent-steps)). Intake never closes an issue and never drops a candidate. This holds for a new candidate too: intake files it even when it is a possible duplicate.

The comparison also holds the issues closed as completed and the pull requests merged in the last 90 days, with the same embeddings. When the model names one of them as the same change, intake records the flag `intake.duplicate_of` in the job record, in the same write as the Priority. The flag holds the number of the issue or the pull request and the time. A pull request flags only when it changed a path that the candidate names in its title or body, so a shared theme is no flag. The stage job leaves a flagged item out for 7 days, and `devops roadmap inbox` lists the item after that hold for an agent review of the flag ([inbox](inbox.md)). Intake sends no close request for a flagged item.

A run can stop after it filed a new candidate. The next run finds the open issue that has the same title and body, and places that issue. It files no second issue.

To keep an issue off the roadmap, close it as not planned:

```text
devops gh issue close <number> -r 'not planned'
```

## Jev for the proposal

The mode of the decision point `intake.proposal` under `roadmap.decisions` controls Jev in intake (ADR 0044). `off` is the default and makes no Jev request. `shadow` keeps the `triage` model for every label and every flag, and records what TypeSafe Jev (`typesafe/jev-1.14`) would answer alongside an ADR 0044 decision record. `on` asks Jev for the fields of the proposal in place of the `triage` model, once the point passes its fit bar (`intake_proposal_cuts.json`). Jev must not decide yet: use `shadow` to gather labelled outcomes first.

One request holds a question for each field that has a fixed list:

| Field | Question | Answer |
| :--- | :--- | :--- |
| Type | Pick one of the `type/*` labels of the package (`roadmap/workflow_labels.py`). Asked only when the title and the issue give no type. | The label |
| Value, Effort | Score a rubric of three levels. | The level, rounded |
| Duplicate | One yes/no question for each nearest item. | A possible original, when the probability reaches 0.90 |

### Mode `on`

Jev writes no text, so the reason lines say which option Jev chose and how sure it was. Jev gives no urgency facts, no evidence for a P0 and no related item, so a Jev proposal receives `P2-Medium` unless caller-attached evidence is confirmed. The proposal goes to the same checks as the proposal of the `triage` model, so the checks decide which values stand, and a flagged duplicate only flags: the candidate is still placed.

Intake uses the `triage` model for the whole proposal when a Jev request fails, times out after 30 seconds, or gives a choice or score with a confidence below the prior `0.60` cut in `src/devops_cli/roadmap/intake/intake_proposal_cuts.json`.

Do not set `on` before `devops roadmap eval jev` shows that Jev flags no more false duplicates than the `triage` model, and before the shadow records satisfy the fit bar. The command runs both models on the duplicate cases and on 25 closed issues with the labels a person set, stops before its first call when it needs more calls than `--max-calls`, and appends each completed run's date, model, and combined score (`0.00` to `1.00`) to `.data/roadmap/jev_eval_scores.jsonl`. With `--min-confidence`, it counts a Jev answer below that confidence as no answer; the default 0 takes every answer to measure what Jev knows.

### Mode `shadow`

After the `triage` model answers and the checks of intake accept the reply, intake asks Jev the same questions, one request for each candidate (about 0.0001 USD). This Jev call sends the text of the title and the issue to OpenRouter through the Jev pass-through `/v1/systemone`, also when `ai.tasks.intake` runs on a local model in the cluster, and the pass-through cannot set `data_collection`, so the OpenRouter account privacy setting applies. Intake refuses a candidate that holds a secret before it sends any model call. Jev changes nothing: no label, no flag and no comment come from it. A Jev error or timeout changes nothing too. It writes the fallback decision record and continues.

Intake records the observation in the job record of the issue, as the mark `intake.jev_shadow`, in the same write as the Priority, and writes one ADR 0044 decision record (`devops_cli_decision_point_total` with `point="intake.proposal"`). The mark holds the time of the proposal and, for each field, three values: the Jev answer, its probability, and the `triage` answer. A candidate that Jev could not answer has no mark.

To read the records, run:

```text
devops roadmap eval jev --from-shadow
```

The command reads every issue of the repository (GitHub reads, no model request, no write). For each field it prints how often Jev and the `triage` model agree, how often each equals the label the issue holds now, how often only one of them does, and how often Jev is right in each band of its probability (below 60%, 60 to 75%, 75 to 90%, 90% and above). For the duplicate it counts the flags of each model against the issues that GitHub shows closed as a duplicate. The final label is a weak truth: intake writes the `triage` label, and a label that no person changed counts as final. Read the columns "only Jev" and "only triage" first.

## The issue listing

Intake compares each candidate with every item and with every issue closed as not planned, so each run needs every issue of the repository. Intake keeps a snapshot of the issue listing in `roadmap/listing/<owner>/<name>.json` under the data directory: `devops roadmap intake` on a workstation. Outside devops-cli's own repository, `devops roadmap intake` keeps the snapshot under `~/.local/share/devops-cli`, where a project review reads it too (#9976). The snapshot holds the parsed record of each issue and pull request, the schema key of the records, the time of its last full read and a watermark. The schema key is the first 16 hex characters of the sha256 of the JSON schema of `IssueRecord`, so a release that keeps the record schema keeps the snapshot.

- A run reads the open issues and pull requests (`state=open`), and then the ones that changed since the watermark: `state=all`, `sort=updated`, `direction=desc` and `since=<watermark>`. Each issue of the two reads replaces its record, and the later read wins. Each read is one request for each 100 issues.
- An open issue of the snapshot that is in neither read left the repository: a person deleted or transferred it. The run takes it out of the listing and of the snapshot. A closed issue that left stays until the next full read.
- The new watermark is the earlier of the start of the read and the newest `updated_at` that GitHub gave, less 60 seconds. Thus a local clock ahead of GitHub's clock skips no change.
- GitHub does not move the `updated_at` of a parent when a sub-issue joins or leaves it. The read of the open issues gives the count of each open parent at that time. An open issue that joins, leaves or closes after that read moves the count, and so does an issue that the snapshot holds as closed and that reopens. An issue that closes just before that read and reopens just after it can make the count wrong for one run. A changed issue that joined or left a closed parent moves the count of that parent by one.
- A run reads the whole listing and writes a new snapshot when neither its local file nor the shared tier (below) keeps a fit snapshot, and on `--full`. A snapshot is fit when it can be read, its schema key is the current one, and its last full read is younger than 24 hours. The full read removes each issue that left the repository.
- The snapshot is a copy of GitHub, which stays the source of truth. A snapshot that intake cannot read or write gives a warning. A failed write keeps the earlier file, because intake writes a temporary file and renames it.

In a sweep, the row `intake` only submits the unit of a batch pass. A unit of `roadmap-intake` runs in a pod with no volume (#4567), so it has no local snapshot, and `devops roadmap step intake` starts from the shared copy below (#11348). A pass then sends two listing requests when 100 or fewer issues are open and 100 or fewer changed. A pass that finds no fit shared copy reads the whole listing. The poll still reconciles each change that moved an `updated_at` (ADR 0077), and the full read of each day removes a closed issue that left the repository. The Workflows `roadmap-sweep` and `roadmap-metrics` have their own snapshot files, in `listing-sweep` and `listing-metrics` of the state directory (#4854, #11118). The reads of one process share one parsed snapshot of each repository: a read starts from the snapshot that the process loaded or kept, loads its file only when the process holds none, and writes its file only when the listing changed. A round that changed nothing still checks the visibility and renews the shared copy. Each local file sits under a shared copy of each public repository in the cache Valkey `valkey-devops` (`TieredSnapshotStore` in `src/devops_cli/roadmap/stores/listing_shared.py`, #4668). A run takes the fit copy with the newer watermark, so a pod with no local snapshot reads only the open issues and the changes since the shared watermark. A writer replaces the shared copy only when its watermark is not older. The threads of one process share one store, which keeps the records of the last shared copy that it wrote or read, so a thread takes a copy that another thread wrote with no scan of Valkey. Two threads that load one repository at the same time share one scan, and a save compresses only the records that it sends. A save of the records that the shared copy already holds sends no record, so a round of a quiet repository sends only reads of `meta` and one TTL command to Valkey. While Valkey is down, a run reads and writes its local file only. The shared tier holds a copy of a private repository only for a process that connects as the ACL user `sweep`, as the pods of the Service do (#4704). A private answer of the visibility read removes the shared copy, and a process keeps a public or a private answer for 30 minutes. A failed read of the visibility gives an unknown answer: the round does not use or write the shared copy, and reads the visibility again after 60 s (#6611). A save comes only after a public answer, so an unknown answer removes a copy whose last save is older than 30 minutes, and leaves a fresher copy. Valkey checks the age again when it removes the copy, so a save during the visibility read keeps the copy. Thus a round removes the shared copy of a repository that became private at most 1 hour after the change, at the first run after that: the bound that the owner accepted on 2026-11-21. A save whose records pass 128 MiB of JSON, the total bound of one load, writes no shared copy. `devops_cli_brain_reads_total{store="snapshot"}` counts where each load came from: `local`, `shared`, `source` for a full read, `fallback` when the shared tier fails or its copy is a miss, `private`, and `unknown` for a failed visibility read. `devops_cli_brain_writes_total{store="snapshot"}` counts `private`, `unknown`, `removed` for a copy that a private answer or a stale unknown answer removed, and `oversize` for a save past a bound. `devops_cli_brain_github_requests_saved_total` counts the listing pages that a shared copy saved.

## A failed write

A write of GitHub can fail for one candidate, for example with a status 502. Intake skips that candidate, places the others, and then the run fails and names it.

The Service keeps the failure in its intake record, beside `schedule.json`, and not in the job record of the issue. The issue is a candidate, not an item, so it gets no mark. The record holds the step (`place`), the failure class (`ci_infra` for an error of GitHub), the count of failures in a row and the time of the last one. The next rounds leave the candidate out until the wait of the class has passed (`RETRY_AFTER` in `roadmap/failure.py`: 1 hour for `ci_infra`). They make no triage call and no embedding call for it, and the candidate does not make intake due. After the wait, intake decides the candidate again. A candidate that is placed, closed or no candidate any more loses its entry. A change that a person made to the Item while the job worked is no failure and leaves no entry. A webhook update of the issue keeps the wait, and `devops roadmap intake` keeps no record, so it waits for nothing.

## When the Service runs intake

The Service runs no intake selection. A webhook delivery of `issues` `opened`, `edited` or `reopened` makes the router create the `roadmap-intake` unit of its one issue at once (ADR 0077). The row `intake` of the poll submits the batch unit when one of these is true:

- The last run is as old as its interval or older: `roadmap.intake.interval_minutes`, 29 minutes by default, or `roadmap.intake.backlog_interval_minutes` while the last run counted `roadmap.intake.backlog_threshold` or more candidates (#5470).
- An issue reopened since the last run.
- The last run left a fresh candidate.
- The repository has an issue newer than the newest issue that a run saw.

The issue events report no opened issue, so the poll reads the newest issue from the first page of the issue listing, newest first, 10 entries a page. The read is conditional, so a page that did not change costs a 304. A pull request does not count. An issue that 10 or more newer pull requests push off the page waits for the interval of the row. The intake record keeps the newest issue that a run saw, as it was when the run started. A scoped intake does not change it, so the poll still runs intake when a delivery of an older issue was lost. When a scoped intake already decided the new issue, the run does not decide it again and sends no model request for it.

## The three modes

| Flag | What the run does |
| :--- | :--- |
| `--dry-run` | Makes no request to GitHub or to a model. It prints the requests that a run makes. |
| `--plan` (the default) | Reads GitHub and calls the model. It writes nothing. It prints each planned change and what the run spent. |
| `--confirm` | Plans as `--plan` does, then makes the writes. |

## The retitle step

`devops roadmap step retitle` checks the title and issue-form rules on open items without a model call or a pod (#5507). The stage job and the implement job leave out an item with a summary over 60 characters or an unlisted type.

- It checks open items (lowest number first, up to `DEFAULT_ROADMAP_RETITLE_LIMIT`, 25, in one pass) for four rules: a summary over 60 characters (`title_length`), an unlisted type (`unlisted_type`), a title with no Conventional Commit type and no word in the position of a type (`missing_type`), and any required section of the repository's `.github/ISSUE_TEMPLATE/` forms that is missing or empty (`missing_section:<label>`). Repositories with no issue form get no body check.
- It records no `missing_type` fault for a parent tracker, because its sub-issues deliver it and no job plans it of its own (#12357).
- It leaves a title whose last change a person made, that is, the last title change on the timeline has the actor type `User` and not an App or another bot (#4620, #5627). The comments of the jobs do not decide it. It writes `retitle.skipped` and no `retitle.fault`, and records the result line `skipped` (`RoadmapJob.RETITLE`).
- For an item that breaks one or more rules, it records `retitle.fault` in the item's job record, increments `devops_cli_roadmap_retitle_faults_total`, and logs the result line `fault`. When an item breaks no rule, it clears `retitle.fault` and logs `clear`. All three outcomes (`fault`, `clear`, `skipped`) are successes; unexpected errors increment `devops_cli_roadmap_retitle_errors_total`.
- It reads the issue forms only when an item is due, and holds the parsed forms of a repository for 1 hour (`CONST_ROADMAP_RETITLE_FORMS_CACHE_SECONDS`).
- With `--dry-run`, the step sends 0 requests, creates no Job, and exits 0 with one JSON result line.
- Intake reads `retitle.fault` before its triage call and rewrites titles that carry `title_length`, `unlisted_type` or `missing_type` faults: it replaces a correctable unlisted type (`security(ssh): x` to `fix(security): x`) using `corrected_title`, asks its triage call for a `title_summary` when the summary exceeds 60 characters, clears `retitle.fault`, and records `devops_cli_roadmap_retitle_fixes_total` and `devops_cli_roadmap_retitle_fix_lag_seconds`. It leaves body-only faults alone. For a placed item it reads `retitle.fault` only when `retitle.checked` equals the hash of the item's current title, the text of a person in its body and its `stage.pr` mark (#5627). That text leaves out the refine section and the alternatives block, so a round of those jobs does not start a new check (#9196). A mark for an older title waits for the next retitle pass.
- For the `missing_type` fault, intake writes the type of the `type/*` label of the item and the scope of its `scope/*` label, such as `type/bug` to `fix` and `type/feature` to `feat`, with `commit_type_for_label` (#12357). With no `scope/*` label the title has no scope. The summary is the old title when it has at most 60 characters, with the first letter of its first word in lower case when that word has one capital letter (`The` to `the`); else intake uses the `title_summary` of its triage call. An item with no `type/*` label keeps its title and its fault, and so does a parent tracker. The label `type/infra` gives `build`, not `perf`.
- The Service runs `retitle` as a non-model sweep row, with no clone and no model. The old model row and its command leave with no shim.

## Where the rules are

| Topic | Spec |
| :--- | :--- |
| Duplicate verdict, report lines, no close, retry of a stopped run, the source of a part | [roadmap-intake-duplicates](../../openspec/specs/roadmap-intake-duplicates/spec.md) |
| Type and scope labels from the title | [roadmap-intake-title-labels](../../openspec/specs/roadmap-intake-title-labels/spec.md) |
| Urgency facts, blocker priority checks, P0 evidence parity, and priority evaluation | [roadmap-intake-priority](../../openspec/specs/roadmap-intake-priority/spec.md) |
| What the reason comment holds | [roadmap-intake-reason-comment](../../openspec/specs/roadmap-intake-reason-comment/spec.md) |
| The reply of the model | [roadmap-intake-reply-schema](../../openspec/specs/roadmap-intake-reply-schema/spec.md) |
| The snapshot of the issue listing and the read of the changed issues | [roadmap-intake-listing](../../openspec/specs/roadmap-intake-listing/spec.md) |
| Intake of one issue on an `issues` event of GitHub | [roadmap-scoped-updates](../../openspec/specs/roadmap-scoped-updates/spec.md) |
| The disk cache of the embeddings | [embedding-disk-cache](../../openspec/specs/embedding-disk-cache/spec.md) |
| Jev for the proposal fields, and the comparison with the `triage` model | [roadmap-intake-jev](../../openspec/specs/roadmap-intake-jev/spec.md) |
| The evaluation of the duplicate verdict | `devops roadmap eval intake`, in [roadmap-intake-duplicates](../../openspec/specs/roadmap-intake-duplicates/spec.md) |
